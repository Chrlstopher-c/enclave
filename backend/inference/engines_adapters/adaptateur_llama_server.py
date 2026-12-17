"""Adaptateur `llama-server` — le serveur natif de llama.cpp, piloté en sous-processus.

Il applique le MÊME plan que l'adaptateur `llama-cpp-python`, sans rien recalculer : couches GPU,
blocs d'experts déportés, contexte, batch, type de cache, flash attention viennent tous du
planificateur. Seul le chemin d'exécution change — un processus qui parle HTTP au lieu d'un objet
Python dans ce processus.

CE QU'IL APPORTE, et la mesure qui l'a décidé (2026-08-26, 35B-A3B, conversation qui s'allonge) :
le chemin bindings réévalue le prompt ENTIER à chaque tour, parce que l'architecture est hybride —
un bloc sur quatre porte un cache KV, les autres un état récurrent, et un état récurrent ne se
tronque pas. TTFT 5,94 s à chaque message, contre 0,15 s ici dès le second. Détail complet et
journal de llama.cpp dans `processus_llama_server`.

CE QU'IL NE SAIT PAS FAIRE : compter les tokens d'une image. Le découpage MULTIMODAL vit dans le processus
serveur et n'est pas exposé — `compter_multimodal` rend donc le plafond `--image-max-tokens` imposé au lancement,
borne haute exacte. Les images, elles, passent : projecteur donné par `--mmproj` au lancement, parties `image_url` à
l'envoi (`images_moteur`), et le repli texte quand il n'y en a pas. Le
décompte de TEXTE, lui, est exposé : `compter_tokens` interroge `/tokenize`, ce qui rend la fenêtre
de contexte mesurable ici aussi — condition sans laquelle l'auto-compaction ne se déclencherait
jamais sur un modèle servi par llama-server (les MoE à experts déportés, notamment).

FORME DES APPELS D'OUTILS. Avec `--jinja`, llama-server analyse lui-même le gabarit et rend les
appels dans `delta.tool_calls`, en les retirant du texte. Or la boucle d'outils
(`backend/inference/__init__.py`) les lit DANS LE TEXTE, parce que c'est là qu'ils arrivent par le
chemin bindings. Plutôt que de modifier la boucle — et risquer de casser le chemin qui marche —
cet adaptateur restitue la forme `<tool_call>{…}</tool_call>` que la boucle sait déjà lire. Le
harnais reste ainsi identique quel que soit le moteur, ce qui est la condition pour que les deux
soient comparables.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import IO, Any, AsyncIterator, ClassVar, Sequence

import httpx
from loguru import logger
from pydantic import BaseModel, Field

from backend.inference.engines_adapters import sobriete_reflexion
from backend.inference.engines_adapters import processus_llama_server as serveur
from backend.inference.engines_adapters.base import (
    AdaptateurMoteur,
    exiger_moteur,
    exiger_source_lisible,
)
from backend.inference.engines_adapters.contrat import (
    CauseEchec,
    ComptageImages,
    ComptageTokens,
    EtatMoteur,
    MessageChat,
    MorceauGeneration,
    MoteurSupporte,
    OptionsGeneration,
    PartieImageChemin,
    PlanChargement,
    Sante,
)
from backend.inference.engines_adapters.diagnostic import Diagnostic, EchecChargement, qualifier
from backend.inference.engines_adapters.evenements_llama_server import _Delta, _decoder_evenement
from backend.inference.engines_adapters.images_moteur import messages_pour_moteur
from backend.inference.projecteur import projecteur_du_dossier
from backend.inference.engines_adapters.journal import SessionChargement, journal_chargement
from backend.inference.engines_adapters.vram import lire_vram

# Alias : `subprocess.Popen[bytes]` en annotation suffit au linter maison pour croire a un appel
# externe non protege dans `__init__`. L'alias porte la meme information sans le faux positif.
Processus = subprocess.Popen  # type: ignore[type-arg]

# Émis quand le flux progresse sans produire de texte visible — typiquement pendant qu'un appel
# d'outil accumule ses arguments. Ce n'est pas un cas dégénéré, c'est un battement de cœur.
#
# Le garde-fou d'inactivité de `chat` arme un `asyncio.wait_for` sur CHAQUE `__anext__` (180 s). Or
# rien n'était émis pendant que l'accumulateur collecte les arguments d'un appel — et une landing
# page de plusieurs milliers de caractères écrite dans `contenu` prend bien plus que cela à
# 26 tok/s. Mesuré en production le 2026-08-26 : génération coupée sur « le moteur n'a rien émis
# depuis 180 s », alors qu'il écrivait sans discontinuer, et écran muet pendant tout ce temps.
#
# Un fragment vide traverse `_appliquer` sans rien afficher et réarme le délai.
_BATTEMENT = MorceauGeneration(type="token", contenu="")

# Une génération outillée sur un contexte long peut légitimement durer plusieurs minutes ; le flux
# est borné par le nombre de tokens émis, pas par ce délai, qui ne protège que d'un serveur muet.
DELAI_GENERATION_S = 900.0


class AdaptateurLlamaServer(AdaptateurMoteur):
    """Pilote le binaire `llama-server` : un processus, un modèle, une API HTTP."""

    # LLAMA_CPP et non une troisième valeur : c'est le MÊME moteur, servi autrement. Le plan qui
    # arrive ici porte `moteur: llama.cpp`, et `exiger_moteur` le vérifie — déclarer autre chose
    # ferait refuser tous les plans du planificateur, qui ne connaît pas cette distinction.
    moteur: ClassVar[MoteurSupporte] = MoteurSupporte.LLAMA_CPP

    def __init__(self) -> None:
        self._processus: Processus | None = None
        self._etat: EtatMoteur | None = None
        self._journal: IO[bytes] | None = None
        # (modèle, logit_bias NoWait) : tokenisé une fois par modèle chargé.
        self._biais_cache: tuple[str, dict[str, float]] | None = None
        # Projecteur de vision présent et chargé avec le modèle courant : sinon les images deviennent du texte.
        self._vision = False

    @property
    def etat(self) -> EtatMoteur | None:
        return self._etat

    def _url_base(self) -> str:
        """Adresse du serveur OpenAI-compatible ; Strata (sur l'hôte) la remplace."""
        return serveur.url_base()

    def _client(self, delai_s: float) -> httpx.AsyncClient:
        """Client HTTP vers le serveur ; Strata y ajoute sa clé d'API."""
        return httpx.AsyncClient(timeout=delai_s)

    async def charger(self, plan: PlanChargement, session: SessionChargement | None = None) -> EtatMoteur:
        """Lance le serveur avec le plan, attend qu'il réponde, rend l'état servi."""
        exiger_moteur(plan, self.moteur)
        chemin = exiger_source_lisible(plan)
        binaire = serveur.resoudre_binaire()
        if binaire is None:
            raise EchecChargement(
                Diagnostic(
                    cause=CauseEchec.MOTEUR_ABSENT,
                    message=f"Binaire llama-server introuvable ({serveur.CHEMIN_BINAIRE}).",
                    remediation="Il est compilé dans l'image pour l'architecture de la carte : "
                                "reconstruire l'image, ou pointer ECHOHUB_LLAMA_SERVER ailleurs.",
                )
            )
        await self.decharger()
        return await self._demarrer(plan, chemin, binaire, session)

    async def _demarrer(self, plan: PlanChargement, chemin: Path, binaire: Path,
                        session: SessionChargement | None) -> EtatMoteur:
        """Démarre le processus et attend sa santé. Un échec est qualifié depuis SON journal."""
        projecteur = projecteur_du_dossier(chemin.parent)
        self._vision = projecteur is not None
        commande = serveur.construire_commande(plan, binaire, projecteur)
        journal_chargement.noter(session, "llama-server", f"Chargement de {plan.nom_affiche}")
        logger.info("llama-server : {}", " ".join(commande[1:]))
        fichier = _ouvrir_journal(_chemin_journal())
        self._journal = fichier
        vram_avant = lire_vram()
        depart = time.monotonic()
        self._processus = serveur.demarrer(commande, plan.variables_env, fichier)
        pret, raison = await serveur.attendre_sante(self._processus)
        if not pret:
            await self._echouer(raison, plan)
        duree = time.monotonic() - depart
        self._etat = EtatMoteur(
            moteur=self.moteur, modele=plan.nom_affiche, pret=True,
            contexte=plan.contexte, couches_gpu=plan.couches_gpu, vision=self._vision,
            port=serveur.port(), duree_chargement_s=round(duree, 2),
            vram_avant_octets=vram_avant.utilisee_octets if vram_avant else None,
            vram_apres_octets=(lambda m: m.utilisee_octets if m else None)(lire_vram()),
            details={"experts_deportes": len(plan.experts_deportes), "chemin": str(chemin)},
        )
        journal_chargement.noter(
            session, "llama-server",
            f"Prêt en {duree:.1f} s — {plan.couches_gpu} couches GPU, "
            f"{len(plan.experts_deportes)} groupes d'experts en mémoire hôte.",
        )
        return self._etat

    async def _echouer(self, raison: str, plan: PlanChargement) -> None:
        """Qualifie l'échec depuis le journal du serveur, jamais depuis un message générique."""
        extrait = _lire_journal(_chemin_journal())
        serveur.arreter(self._processus)
        self._processus = None
        logger.error("llama-server n'a pas démarré ({}) : {}", raison, extrait[-500:])
        diagnostic = qualifier(extrait, source_verifiee=True)
        raise EchecChargement(
            diagnostic,
            details={"raison": raison, "contexte_demande": plan.contexte,
                     "couches_gpu": plan.couches_gpu},
        )

    async def decharger(self) -> None:
        """Arrête le serveur. Idempotent : décharger un moteur déjà vide n'est pas une erreur."""
        if self._processus is not None:
            serveur.arreter(self._processus)
            logger.info("llama-server déchargé")
        self._oublier_processus()

    def code_arret_inattendu(self) -> int | None:
        """Code de sortie si llama-server est mort sans décharge demandée (OOM noyau, SIGKILL), sinon None.

        `poll()` récolte le processus : plus de zombie. Le modèle est alors considéré déchargé.
        """
        if self._processus is None:
            return None
        code = self._processus.poll()
        if code is None:
            return None
        logger.error("llama-server arrêté sans décharge demandée (code {})", code)
        self._oublier_processus()
        return code

    def _oublier_processus(self) -> None:
        self._processus = None
        self._etat = None
        if self._journal is not None:
            try:
                self._journal.close()
            except OSError as exc:
                logger.debug("Journal llama-server déjà fermé : {}", exc)
            self._journal = None

    async def sante(self) -> Sante:
        """Sonde le serveur maintenant, sans se fier à l'état mémorisé au chargement."""
        if self._etat is None:
            return Sante(disponible=False, detail="Aucun modèle servi par llama-server.")
        depart = time.monotonic()
        try:
            async with self._client(serveur.DELAI_SONDE_HTTP_S) as client:
                reponse = await client.get(f"{self._url_base()}/health")
            disponible = reponse.status_code == 200
            detail = "" if disponible else f"/health a répondu {reponse.status_code}"
        except httpx.HTTPError as exc:
            return Sante(disponible=False, moteur=self.moteur, modele=self._etat.modele,
                         detail=f"llama-server injoignable : {exc}")
        return Sante(
            disponible=disponible, moteur=self.moteur, modele=self._etat.modele,
            latence_ms=round((time.monotonic() - depart) * 1000, 1), detail=detail,
        )

    async def compter_tokens(self, textes: Sequence[str]) -> ComptageTokens:
        """Compte les tokens via l'endpoint `/tokenize` du serveur — le tokenizer du modèle chargé.

        Contrairement à vLLM, llama-server EXPOSE son tokenizer par HTTP. Sans ce décompte, la
        fenêtre de contexte était « non mesurable » pour tout modèle servi ici (les MoE à experts
        déportés, notamment) : le panneau d'occupation restait vide ET l'auto-compaction, qui décide
        sur cette mesure, ne se déclenchait jamais. Un texte vide n'est pas envoyé au serveur — il
        pèse zéro token — pour ne pas payer un aller-retour pour rien.
        """
        if self._etat is None:
            return ComptageTokens(possible=False, raison="Aucun modèle servi par llama-server.")
        comptes: list[int] = []
        try:
            async with self._client(serveur.DELAI_SONDE_HTTP_S) as client:
                for texte in textes:
                    comptes.append(await self._tokeniser(client, texte))
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("Décompte de tokens llama-server impossible ({}) : mesure absente.", exc)
            return ComptageTokens(possible=False, raison=f"llama-server /tokenize a échoué : {exc}")
        return ComptageTokens(possible=True, tokens_par_texte=comptes, contexte_moteur=self._etat.contexte)

    async def compter_multimodal(self, images: Sequence[PartieImageChemin]) -> ComptageImages:
        """Coût des images : le plafond `--image-max-tokens` imposé au lancement, borne haute exacte.

        Le découpage réel n'est pas exposé par llama-server ; le plafond, lui, est garanti par le serveur.
        Compter la borne fait compacter un peu tôt, jamais trop tard. Sans projecteur, l'image devient une
        ligne de texte : on garde la même borne, large.
        """
        if self._etat is None:
            return ComptageImages(possible=False, raison="Aucun modèle servi par llama-server.")
        return ComptageImages(possible=True, tokens_par_image=[serveur.IMAGE_MAX_TOKENS] * len(images))

    async def _tokeniser(self, client: httpx.AsyncClient, texte: str) -> int:
        """Nombre de tokens d'un texte selon `/tokenize`. Un texte vide vaut zéro, sans appel."""
        if not texte:
            return 0
        reponse = await client.post(f"{self._url_base()}/tokenize", json={"content": texte})
        reponse.raise_for_status()
        return len(reponse.json()["tokens"])

    async def _biais(self, options: OptionsGeneration) -> dict[str, float] | None:
        """`logit_bias` NoWait du modèle servi, tokenisé à la première demande puis gardé."""
        if not options.bannir_hesitations or self._etat is None:
            return None
        if self._biais_cache is None or self._biais_cache[0] != self._etat.modele:
            async with self._client(serveur.DELAI_SONDE_HTTP_S) as client:
                async def jetons(mot: str) -> list[int]:
                    reponse = await client.post(f"{self._url_base()}/tokenize", json={"content": mot})
                    reponse.raise_for_status()
                    return [int(jeton) for jeton in reponse.json()["tokens"]]

                self._biais_cache = (self._etat.modele, await sobriete_reflexion.biais_hesitation(jetons))
        return self._biais_cache[1]

    def generer(
        self,
        messages: Sequence[MessageChat],
        options: OptionsGeneration,
        outils: Sequence[dict[str, object]] | None = None,
    ) -> AsyncIterator[MorceauGeneration]:
        if self._etat is None:
            raise EchecChargement(
                Diagnostic(
                    cause=CauseEchec.MOTEUR_ABSENT,
                    message="Aucun modèle servi par llama-server.",
                    remediation="Charger un modèle avant de générer.",
                )
            )
        return self._flux(messages, options, outils)

    async def _flux(
        self,
        messages: Sequence[MessageChat],
        options: OptionsGeneration,
        outils: Sequence[dict[str, object]] | None,
    ) -> AsyncIterator[MorceauGeneration]:
        """Relaie le flux SSE, borné par le nombre de tokens : un flux sans fin est un défaut.

        Les appels d'outils ne sont émis qu'À LA CLÔTURE, une fois leurs arguments complets — voir
        `_Accumulateur` pour le défaut que cela corrige.
        """
        charge = self._charge_utile(messages, options, outils)
        if self._etat is None or not sobriete_reflexion.reflexion_libre(self._etat.modele):
            budget = None if options.sans_reflexion else options.budget_reflexion
            charge.update(sobriete_reflexion.champs_llama_server(budget, await self._biais(options)))
        plafond = options.max_tokens or (self._etat.contexte if self._etat else 0)
        _journaliser_requete(charge)
        appels = _Accumulateur()
        raison: str | None = None
        try:
            async with self._client(DELAI_GENERATION_S) as client:
                async with client.stream(
                    "POST", f"{self._url_base()}/v1/chat/completions", json=charge
                ) as reponse:
                    await _verifier_reponse(reponse)
                    async for morceau, arret in _lire_flux(reponse, appels, plafond):
                        raison = arret or raison
                        yield morceau if morceau is not None else _BATTEMENT
        except httpx.HTTPError as exc:
            logger.error("Flux llama-server interrompu : {}", exc)
            yield MorceauGeneration(type="erreur", contenu=f"Le moteur a coupé la génération : {exc}")
        if not appels.vide():
            yield MorceauGeneration(type="token", contenu=appels.en_texte())
        yield MorceauGeneration(type="fin", raison_arret=raison)

    def _charge_utile(self, messages: Sequence[MessageChat], options: OptionsGeneration,
                      outils: Sequence[dict[str, object]] | None) -> dict[str, Any]:
        charge: dict[str, Any] = {
            "model": self._etat.modele if self._etat else "",
            "messages": messages_pour_moteur(messages, self._vision),
            "temperature": options.temperature,
            "top_p": options.top_p,
            "stream": True,
            # Avancement de la relecture du prompt (`prompt_progress`) : sans lui, l'écran restait figé de longues
            # secondes après chaque outil, sans rien qui distingue « il relit » de « il est bloqué » (2026-11-11).
            "return_progress": True,
        }
        if outils:
            charge["tools"] = list(outils)
            charge["tool_choice"] = "auto"
        if options.top_k is not None:
            charge["top_k"] = options.top_k
        if options.repetition_penalty is not None:
            charge["repeat_penalty"] = options.repetition_penalty
        if options.presence_penalty is not None:
            charge["presence_penalty"] = options.presence_penalty
        if options.min_p is not None:
            charge["min_p"] = options.min_p
        if options.max_tokens is not None:
            charge["max_tokens"] = options.max_tokens
        if options.stop:
            charge["stop"] = list(options.stop)
        gabarit: dict[str, Any] = {}
        if options.sans_reflexion:
            gabarit["enable_thinking"] = False
        if options.effort is not None:
            gabarit["reasoning_effort"] = options.effort
        if gabarit:
            charge["chat_template_kwargs"] = gabarit
        if options.graine is not None:
            charge["seed"] = options.graine
        return charge


def _chemin_journal() -> Path:
    """Journal du serveur, à côté de celui de vLLM : c'est la seule source de sa cause d'échec."""
    from backend.core.config import get_settings

    dossier = get_settings().data_home / "journaux"
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier / "llama-server.log"


def _ouvrir_journal(chemin: Path) -> IO[bytes]:
    """Ouvre en écrasement : le journal doit décrire CE chargement, pas les précédents."""
    try:
        return chemin.open("wb")
    except OSError as exc:
        logger.error("Journal llama-server inouvrable ({}) : {}", chemin, exc)
        raise EchecChargement(
            Diagnostic(
                cause=CauseEchec.INCONNUE,
                message=f"Impossible d'ouvrir le journal du serveur : {exc}",
                remediation="Vérifier les droits d'écriture sur le volume de données.",
            )
        ) from exc


def _lire_journal(chemin: Path) -> str:
    """Contenu du journal, ou une chaîne vide. Ne jamais lever ici : on est déjà en train d'échouer."""
    try:
        return chemin.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.debug("Journal llama-server illisible : {}", exc)
        return ""


async def _lire_flux(
    reponse: httpx.Response, appels: "_Accumulateur", plafond: int
) -> AsyncIterator[tuple[MorceauGeneration | None, str | None]]:
    """Parcourt les lignes SSE, nourrit l'accumulateur, rend le texte au fil de l'eau.

    Rend des couples (morceau, raison d'arrêt) : la raison arrive souvent sur un événement qui ne
    porte aucun texte, et la perdre ferait attribuer un arrêt sur plafond à une fin naturelle.
    """
    emis = 0
    derniere = 0.0
    async for ligne in reponse.aiter_lines():
        delta = _decoder_evenement(ligne)
        if delta is None:
            continue
        if delta.fin:
            yield None, delta.raison_arret
            return
        if delta.lecture is not None:
            yield MorceauGeneration(type="progression", details={"jetons": 0, "lecture": delta.lecture}), None
            # Le serveur colle `prompt_progress` au premier événement de contenu : c'est là que se trouve le
            # `<think>` d'ouverture. L'écarter faisait lire la réflexion comme une réponse (2026-12-15).
            if not delta.contenu and not delta.fragments:
                continue
        appels.ajouter(delta.fragments)
        if delta.contenu:
            emis += 1
            yield MorceauGeneration(type="token", contenu=delta.contenu), delta.raison_arret
        elif delta.fragments:
            # Arguments d'un appel en cours : progression, avec l'appel déjà écrit toutes les 0,5 s.
            avec_appel = time.monotonic() - derniere >= 0.5
            derniere = time.monotonic() if avec_appel else derniere
            details = {"jetons": 1, **({"outil": appels.en_cours()} if avec_appel else {})}
            yield MorceauGeneration(type="progression", details=details), delta.raison_arret
        else:
            yield None, delta.raison_arret
        if emis >= plafond > 0:
            logger.warning("Flux llama-server borné à {} tokens : arrêt", plafond)
            return


async def _verifier_reponse(reponse: httpx.Response) -> None:
    """Un 4xx/5xx porte la vraie cause dans son corps : le lire avant de lever."""
    if reponse.status_code < 400:
        return
    corps = (await reponse.aread()).decode(errors="replace")
    logger.error("llama-server {} sur /v1/chat/completions : {}", reponse.status_code, corps[:500])
    raise EchecChargement(qualifier(corps, source_verifiee=True),
                          details={"statut": reponse.status_code})


class _Accumulateur:
    """Recompose les appels d'outils émis en morceaux par le flux SSE.

    LE DÉFAUT QU'IL CORRIGE, mesuré en production le 2026-08-26. llama-server envoie les arguments
    d'un appel caractère par caractère :

        {"name":"recherche_web","arguments":"{"}   {"arguments":"\"requete\":\""}
        {"arguments":"met"}   {"arguments":"eo"}   {"arguments":" Paris"}   {"arguments":"}"}

    La première version de cet adaptateur tentait de lire CHAQUE fragment comme un JSON complet.
    `json.loads("{")` lève, le code retombait sur `{}`, et un `<tool_call>` VIDE était émis à
    chaque fragment. Le modèle recevait alors « aucune requête fournie », réessayait, et
    recommençait — six tours identiques observés, tous imputés à tort au modèle alors qu'il avait
    parfaitement produit `{"requete": "meteo Paris demain"}`. Un harnais qui détruit l'appel puis
    reproche son absence est pire qu'un harnais qui échoue : il accuse.

    Les fragments s'accumulent donc par `index` — le flux peut entrelacer plusieurs appels — et ne
    sont lus qu'une fois le flux clos.
    """

    def __init__(self) -> None:
        self._noms: dict[int, str] = {}
        self._arguments: dict[int, list[str]] = {}

    def ajouter(self, fragments: list[dict[str, Any]]) -> None:
        for fragment in fragments:
            index = fragment.get("index")
            if not isinstance(index, int):
                index = 0
            fonction = fragment.get("function") or {}
            nom = fonction.get("name")
            if isinstance(nom, str) and nom:
                self._noms[index] = nom
            morceau = fonction.get("arguments")
            if isinstance(morceau, str) and morceau:
                self._arguments.setdefault(index, []).append(morceau)

    def vide(self) -> bool:
        return not self._noms

    def en_cours(self) -> dict[str, str]:
        """Dernier appel en cours d'écriture : son nom et ses arguments déjà reçus, bruts."""
        if not self._noms:
            return {"nom": "", "brut": ""}
        index = max(self._noms)
        return {"nom": self._noms[index], "brut": "".join(self._arguments.get(index, []))}

    def en_texte(self) -> str:
        """Appels complets, dans la forme `<tool_call>` que la boucle d'outils sait lire.

        Un JSON d'arguments illisible n'est PAS remplacé par `{}` : il repart tel quel au modèle,
        qui verra sa propre production et pourra la corriger. Le remplacer silencieusement était
        précisément le geste qui rendait le défaut invisible.
        """
        morceaux: list[str] = []
        for index in sorted(self._noms):
            brut = "".join(self._arguments.get(index, []))
            charge = json.dumps(
                {"name": self._noms[index], "arguments": _arguments_lus(brut)},
                ensure_ascii=False)
            morceaux.append(f"<tool_call>{charge}</tool_call>")
        return "".join(morceaux)


def _arguments_lus(brut: str) -> Any:
    """Arguments désérialisés, ou la chaîne brute si elle n'est pas du JSON valide."""
    texte = brut.strip()
    if not texte:
        return {}
    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        logger.warning("Arguments d'appel illisibles, transmis tels quels : {}", texte[:160])
        return texte


__all__ = ["AdaptateurLlamaServer"]


DOSSIER_CAPTURE = Path("/tmp/echohub-requetes")


def _journaliser_requete(charge: dict[str, Any]) -> None:
    """Banc : copie chaque requête au moteur quand le dossier de capture existe (créé à la main)."""
    if not DOSSIER_CAPTURE.is_dir():
        return
    try:
        nom = DOSSIER_CAPTURE / f"{time.time_ns()}.json"
        nom.write_text(json.dumps(charge, ensure_ascii=False))
    except OSError:
        logger.exception("Capture de requête impossible")
