"""Adaptateur vLLM — serveur OpenAI-compatible piloté comme sous-processus sur un port dédié.

vLLM prélloue la VRAM et ne la rend qu'à l'arrêt du processus : sur 16 Go, aucune cohabitation
n'est possible avec un modèle llama.cpp chargé. L'exclusivité est donc imposée par le superviseur,
et cet adaptateur garantit seulement que son processus meurt complètement quand on le lui demande.

L'attente de démarrage est un sondage réel de `/health`, borné, qui surveille aussi la mort du
sous-processus. En cas d'échec, c'est le journal du sous-processus qui est qualifié : la cause y est
écrite en clair, alors que l'exception côté client ne dit que « connexion refusée ».
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from pathlib import Path
from typing import IO, Any, AsyncIterator, Sequence

import httpx
from loguru import logger

from backend.inference.engines_adapters import sobriete_reflexion
from backend.inference.engines_adapters import processus_vllm
from backend.inference.engines_adapters.adaptateur_llama_server import _Accumulateur
from backend.inference.engines_adapters.base import AdaptateurMoteur, exiger_moteur, exiger_source_lisible
from backend.inference.engines_adapters.contrat import (
    CauseEchec,
    ComptageTokens,
    EtatMoteur,
    MessageChat,
    MorceauGeneration,
    MoteurSupporte,
    OptionsGeneration,
    PlanChargement,
    Sante,
)
from backend.inference.engines_adapters.diagnostic import Diagnostic, EchecChargement, qualifier
from backend.inference.engines_adapters.images_moteur import messages_pour_moteur
from backend.inference.engines_adapters.journal import NiveauEntree, SessionChargement, journal_chargement
from backend.inference.engines_adapters.vram import MesureVram, lire_vram

DELAI_GENERATION_S = 600.0
DELAI_SONDE_S = 5.0


# Deux formulations du même échec d'un premier chargement à froid (mesure de mémoire faussée par la
# compilation) ; la seconde, vue le 2026-11-10 sur un contexte de 128K, réussit au réessai cache chaud.
SIGNES_COMPILATION_FROIDE = ("No available memory for the cache blocks", "larger than the available KV cache memory")


class AdaptateurVllm(AdaptateurMoteur):
    """Pilote un serveur vLLM local, un modèle à la fois."""

    moteur = MoteurSupporte.VLLM

    def __init__(self) -> None:
        self._processus: subprocess.Popen[bytes] | None = None
        self._journal_fichier: IO[bytes] | None = None
        self._etat: EtatMoteur | None = None
        # Le modèle chargé a-t-il une tour de vision ? Sinon chaque image devient une ligne de texte.
        self._vision = False
        # (modèle, logit_bias NoWait) : tokenisé une fois par modèle chargé.
        self._biais_cache: tuple[str, dict[str, float]] | None = None

    @property
    def etat(self) -> EtatMoteur | None:
        return self._etat

    async def charger(self, plan: PlanChargement, session: SessionChargement | None = None) -> EtatMoteur:
        exiger_moteur(plan, self.moteur)
        exiger_source_lisible(plan)
        await processus_vllm.nettoyer_orphelin()

        interpreteur = processus_vllm.resoudre_interpreteur()
        commande = processus_vllm.construire_commande(plan, interpreteur)
        self._vision = processus_vllm.est_multimodal(Path(plan.chemin_modele))
        chemin_journal = processus_vllm.chemin_journal()
        vram_avant = lire_vram()
        journal_chargement.noter(
            session, "vllm", f"Démarrage du serveur pour {plan.nom_affiche}",
            details={"commande": commande[1:], "journal": str(chemin_journal),
                     "vram_libre_mo": vram_avant.libre_mo if vram_avant else None},
        )

        debut = time.perf_counter()
        try:
            pret, raison = await self._demarrer_et_attendre(commande, plan, chemin_journal)
            if not pret and self._compilation_froide(plan, chemin_journal):
                # Premier lancement d'une configuration avec graphes : la compilation à froid (Triton,
                # torch.compile) gonfle le pic mesuré par le profilage, et le cache KV paraît négatif.
                # Le second lancement trouve le cache de compilation chaud et passe (mesuré le
                # 2026-11-10 : -0,29 Gio puis 1,40 Gio, mêmes réglages). Une seule nouvelle tentative.
                journal_chargement.noter(
                    session, "vllm", "Compilation à froid : nouvelle tentative avec le cache chaud",
                    niveau=NiveauEntree.AVERTISSEMENT,
                )
                await self.decharger()
                pret, raison = await self._demarrer_et_attendre(commande, plan, chemin_journal)
        except asyncio.CancelledError:
            # Une annulation pendant le démarrage laisserait un serveur vivant et sa VRAM prise :
            # le sous-processus doit mourir avant que l'annulation ne remonte.
            journal_chargement.noter(
                session, "vllm", "Annulation pendant le démarrage : arrêt du sous-processus",
                niveau=NiveauEntree.AVERTISSEMENT,
            )
            await self.decharger()
            raise
        if not pret:
            await self._echouer(plan, chemin_journal, raison, session)
        return self._enregistrer_etat(plan, time.perf_counter() - debut, vram_avant, session)

    async def _demarrer_et_attendre(
        self, commande: list[str], plan: PlanChargement, chemin_journal: Path,
    ) -> tuple[bool, str]:
        self._journal_fichier = self._ouvrir_journal(chemin_journal)
        self._processus = processus_vllm.demarrer(commande, plan.variables_env, self._journal_fichier)
        processus_vllm.retenir_pid(self._processus.pid)
        return await processus_vllm.attendre_sante(self._processus)

    def _compilation_froide(self, plan: PlanChargement, chemin_journal: Path) -> bool:
        """Échec typique d'un premier lancement compilé : plus de place pour le cache KV au profilage."""
        journal = self._lire_journal(chemin_journal)
        return not plan.mode_eager and any(signe in journal for signe in SIGNES_COMPILATION_FROIDE)

    def _ouvrir_journal(self, chemin: Path) -> IO[bytes]:
        """Journal remis à zéro à chaque démarrage : un fichier qui couvre le run en cours est lisible."""
        try:
            return open(chemin, "wb")
        except OSError as exc:
            logger.error("Journal vLLM {} inutilisable : {}", chemin, exc)
            raise EchecChargement(
                Diagnostic(
                    cause=CauseEchec.MOTEUR_ABSENT,
                    message=f"Impossible d'écrire le journal du moteur vLLM : {exc}",
                    remediation="Vérifier les droits du répertoire de logs et le montage du volume de données.",
                )
            ) from exc

    async def _echouer(
        self,
        plan: PlanChargement,
        chemin_journal: Path,
        raison: str,
        session: SessionChargement | None,
    ) -> None:
        """Qualifie l'échec à partir du journal du sous-processus, puis nettoie. Lève toujours."""
        texte = self._lire_journal(chemin_journal)
        diagnostic = qualifier(f"{raison}\n{texte}", source_verifiee=True)
        if diagnostic.cause is CauseEchec.INDETERMINEE and "aucune réponse" in raison:
            diagnostic = Diagnostic(
                cause=CauseEchec.DELAI_DEPASSE,
                message=f"Le serveur vLLM n'a pas répondu dans la fenêtre de démarrage : {raison}.",
                remediation="Consulter le journal du moteur : le chargement est bloqué, pas seulement lent.",
                indices=diagnostic.indices,
            )
        journal_chargement.noter(
            session, "vllm", f"Échec : {diagnostic.message}",
            niveau=NiveauEntree.ERREUR,
            details={"cause": diagnostic.cause.value, "raison": raison},
        )
        await self.decharger()
        raise EchecChargement(diagnostic, details={"moteur": self.moteur.value, "modele": plan.nom_affiche})

    def _lire_journal(self, chemin: Path) -> str:
        try:
            if self._journal_fichier is not None:
                self._journal_fichier.flush()
            return chemin.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            logger.warning("Journal vLLM illisible : {}", exc)
            return ""

    def _enregistrer_etat(
        self,
        plan: PlanChargement,
        duree: float,
        vram_avant: MesureVram | None,
        session: SessionChargement | None,
    ) -> EtatMoteur:
        vram_apres = lire_vram()
        self._etat = EtatMoteur(
            moteur=self.moteur, modele=plan.nom_affiche, pret=True,
            contexte=plan.contexte, couches_gpu=plan.couches_gpu,
            port=processus_vllm.port_vllm(), duree_chargement_s=round(duree, 2),
            vram_avant_octets=vram_avant.utilisee_octets if vram_avant else None,
            vram_apres_octets=vram_apres.utilisee_octets if vram_apres else None,
            details={"pid": self._processus.pid if self._processus else None},
        )
        journal_chargement.noter(
            session, "vllm", f"Serveur prêt en {duree:.1f} s",
            details={"vram_utilisee_mo": vram_apres.utilisee_mo if vram_apres else None},
        )
        return self._etat

    async def decharger(self) -> None:
        """Tue l'arbre de processus : c'est la seule façon de récupérer la VRAM préallouée."""
        await processus_vllm.arreter(self._processus)
        self._processus = None
        self._etat = None
        if self._journal_fichier is not None:
            try:
                self._journal_fichier.close()
            except OSError as exc:
                logger.warning("Fermeture du journal vLLM imparfaite : {}", exc)
            finally:
                self._journal_fichier = None

    async def sante(self) -> Sante:
        if self._processus is None or self._etat is None:
            return Sante(disponible=False, moteur=self.moteur, detail="Aucun serveur vLLM démarré.")
        code_sortie = self._processus.poll()
        if code_sortie is not None:
            return Sante(
                disponible=False, moteur=self.moteur, modele=self._etat.modele,
                detail=f"Le sous-processus vLLM s'est arrêté (code {code_sortie}).",
            )
        debut = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=DELAI_SONDE_S) as client:
                reponse = await client.get(f"{processus_vllm.url_base()}/health")
            disponible = reponse.status_code == 200
            detail = "" if disponible else f"/health a répondu {reponse.status_code}"
        except httpx.HTTPError as exc:
            logger.warning("Sonde vLLM en échec : {}", exc)
            return Sante(disponible=False, moteur=self.moteur, modele=self._etat.modele, detail=str(exc))
        return Sante(
            disponible=disponible, moteur=self.moteur, modele=self._etat.modele,
            latence_ms=round((time.perf_counter() - debut) * 1000, 2), detail=detail,
        )

    async def compter_tokens(self, textes: Sequence[str]) -> ComptageTokens:
        """Compte les tokens par `/tokenize` du serveur vLLM — le tokenizer du modèle chargé.

        Sans lui, la fenêtre était « non mesurable » sous vLLM : l'auto-compaction ne se déclenchait
        jamais, le contexte montait jusqu'à la limite et vLLM refusait la requête suivante (« maximum
        context length is 64512 tokens », 2026-11-10 : génération perdue au milieu d'une tâche).
        """
        if self._etat is None:
            return ComptageTokens(possible=False, raison="Aucun modèle servi par vLLM.")
        comptes: list[int] = []
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                for texte in textes:
                    comptes.append(await self._tokeniser(client, texte))
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("Décompte de tokens vLLM impossible ({}) : mesure absente.", exc)
            return ComptageTokens(possible=False, raison=f"vLLM /tokenize a échoué : {exc}")
        return ComptageTokens(possible=True, tokens_par_texte=comptes, contexte_moteur=self._etat.contexte)

    async def _tokeniser(self, client: httpx.AsyncClient, texte: str) -> int:
        if not texte:
            return 0
        corps = {"model": self._etat.modele if self._etat else "", "prompt": texte, "add_special_tokens": False}
        reponse = await client.post(f"{processus_vllm.url_base()}/tokenize", json=corps)
        reponse.raise_for_status()
        return int(reponse.json()["count"])

    async def _biais(self, options: OptionsGeneration) -> dict[str, float] | None:
        """`logit_bias` NoWait du modèle servi, tokenisé à la première demande puis gardé."""
        if not options.bannir_hesitations or self._etat is None:
            return None
        if self._biais_cache is None or self._biais_cache[0] != self._etat.modele:
            biais = await self._tokeniser_hesitations(self._etat.modele)
            if biais is None:
                return None
            self._biais_cache = (self._etat.modele, biais)
        return self._biais_cache[1]

    async def _tokeniser_hesitations(self, modele: str) -> dict[str, float] | None:
        try:
            async with httpx.AsyncClient(timeout=DELAI_GENERATION_S) as client:
                async def jetons(mot: str) -> list[int]:
                    corps = {"model": modele, "prompt": mot, "add_special_tokens": False}
                    reponse = await client.post(f"{processus_vllm.url_base()}/tokenize", json=corps)
                    reponse.raise_for_status()
                    return [int(jeton) for jeton in reponse.json()["tokens"]]

                return await sobriete_reflexion.biais_hesitation(jetons)
        except httpx.HTTPError as exc:
            logger.warning("NoWait indisponible sur vLLM : {}", exc)
            return None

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
                    message="Aucun modèle servi par vLLM.",
                    remediation="Charger un modèle avant de générer.",
                )
            )
        return self._flux(messages, options, outils)

    async def _flux(
        self,
        messages: Sequence[MessageChat],
        options: OptionsGeneration,
        outils: Sequence[dict[str, object]] | None = None,
    ) -> AsyncIterator[MorceauGeneration]:
        """Relaie le flux SSE de vLLM, borné par le contexte servi : un flux sans fin est un bug."""
        charge_utile = self._charge_utile(messages, options, outils)
        if self._etat is None or not sobriete_reflexion.reflexion_libre(self._etat.modele):
            budget = None if options.sans_reflexion else options.budget_reflexion
            charge_utile.update(sobriete_reflexion.champs_vllm(budget, await self._biais(options)))
        plafond = options.max_tokens or (self._etat.contexte if self._etat else 0)
        # Avec `--tool-call-parser`, vLLM rend les appels dans `delta.tool_calls` et les RETIRE du texte.
        # La boucle d'outils les lit dans le texte : ils sont recomposés en `<tool_call>{…}</tool_call>`,
        # exactement comme pour llama-server. Ignorés, les appels disparaissaient sans un mot.
        appels = _Accumulateur()
        lecteur = _LecteurVllm(appels, plafond)
        async with httpx.AsyncClient(timeout=DELAI_GENERATION_S) as client:
            async with client.stream(
                "POST", f"{processus_vllm.url_base()}/v1/chat/completions", json=charge_utile
            ) as reponse:
                await self._verifier_reponse(reponse)
                async for ligne in reponse.aiter_lines():
                    async for morceau in lecteur.lire(ligne, client):
                        yield morceau
                    if lecteur.termine:
                        break
        raison = lecteur.raison
        if not appels.vide():
            yield MorceauGeneration(type="token", contenu=appels.en_texte())
        yield MorceauGeneration(type="fin", raison_arret=raison)

    async def _verifier_reponse(self, reponse: httpx.Response) -> None:
        """Un 4xx/5xx de vLLM porte la vraie cause dans son corps : le lire avant de lever."""
        if reponse.status_code < 400:
            return
        corps = (await reponse.aread()).decode(errors="replace")
        logger.error("vLLM {} sur /v1/chat/completions : {}", reponse.status_code, corps[:500])
        if "maximum context length" in corps:
            diagnostic = Diagnostic(
                cause=CauseEchec.CONTEXTE_TROP_GRAND,
                message="La conversation dépasse la fenêtre de contexte du modèle (maximum context length).",
                remediation="Compacter la conversation (/compact) ou recharger le modèle avec un contexte plus grand.",
            )
        elif reponse.status_code == 400:
            # Requête refusée (gabarit, arguments) : le moteur va bien, c'est la requête qu'il faut citer.
            diagnostic = Diagnostic(cause=CauseEchec.INDETERMINEE,
                                    message=f"vLLM a refusé la requête : {_message_erreur(corps)}",
                                    remediation="Relancer le message ; si ça se répète, joindre ce texte au rapport.")
        else:
            diagnostic = qualifier(corps, source_verifiee=True)
        raise EchecChargement(diagnostic, details={"statut": reponse.status_code})

    def _charge_utile(
        self,
        messages: Sequence[MessageChat],
        options: OptionsGeneration,
        outils: Sequence[dict[str, object]] | None = None,
    ) -> dict[str, Any]:
        charge: dict[str, Any] = {
            "model": self._etat.modele if self._etat else "",
            "messages": messages_pour_moteur(messages, self._vision),
            "temperature": options.temperature,
            "top_p": options.top_p,
            "stream": True,
            # Les jetons bruts arrivent même quand le parseur d'outils retient les arguments jusqu'à la
            # fin d'un paramètre : c'est ce qui rend visible, en direct, un fichier en cours d'écriture.
            "return_token_ids": True,
        }
        if options.top_k is not None:
            charge["top_k"] = options.top_k
        if options.repetition_penalty is not None:
            charge["repetition_penalty"] = options.repetition_penalty
        # Jamais transmis jusqu'ici à vLLM : la carte Qwen3.5 recommande `presence_penalty` (0 à 2)
        # précisément « pour réduire les répétitions sans fin » (vérifié le 2026-11-10).
        if options.presence_penalty is not None:
            charge["presence_penalty"] = options.presence_penalty
        if options.min_p is not None:
            charge["min_p"] = options.min_p
        if options.max_tokens is not None:
            charge["max_tokens"] = options.max_tokens
        if options.stop:
            charge["stop"] = list(options.stop)
        if options.sans_reflexion:
            charge["chat_template_kwargs"] = {"enable_thinking": False}
        if options.graine is not None:
            charge["seed"] = options.graine
        # Outils au format OpenAI, comme l'adaptateur llama-server. `tool_choice: "auto"` exige les
        # options de lancement `--enable-auto-tool-choice`/`--tool-call-parser` (cf. processus_vllm) ;
        # transmis seulement s'il y a des outils, une liste vide ferait refuser certains modèles.
        if outils:
            charge["tools"] = list(outils)
            charge["tool_choice"] = "auto"
        return charge


def _message_erreur(corps: str) -> str:
    """Le `message` d'une erreur OpenAI de vLLM, ou le début du corps brut."""
    try:
        return str(json.loads(corps)["error"]["message"])[:300]
    except (ValueError, KeyError, TypeError):
        return corps[:300]


class _LecteurVllm:
    """Lit le flux SSE de vLLM : texte, fragments d'appels, et progression d'un appel en cours.

    `qwen3_xml` retient tout un paramètre (la liste `fichiers` entière) avant de l'émettre : pendant
    une écriture groupée, rien n'arrivait pendant des minutes. Les `token_ids` de chaque événement,
    eux, arrivent au fil de l'eau ; ceux de l'appel en cours sont détokénisés par vLLM au plus toutes
    les `INTERVALLE_DETOK_S`, pour montrer le fichier en cours et sauver ceux qui sont complets.
    """

    INTERVALLE_DETOK_S = 0.5

    def __init__(self, appels: _Accumulateur, plafond: int) -> None:
        self.appels, self.plafond = appels, plafond
        self.emis, self.raison, self.termine = 0, None, False
        self.nom_outil: str | None = None
        self.ids_outil: list[int] = []
        self.derniere_detok = 0.0

    async def lire(self, ligne: str, client: httpx.AsyncClient) -> AsyncIterator[MorceauGeneration]:
        evenement = _evenement_json(ligne)
        if evenement is None:
            if ligne.strip() == "data: [DONE]":
                self.termine = True
            return
        choix = (evenement.get("choices") or [{}])[0]
        delta = choix.get("delta") or {}
        self.raison = choix.get("finish_reason") or self.raison
        fragments = list(delta.get("tool_calls") or [])
        self.appels.ajouter(fragments)
        for fragment in fragments:
            nom = (fragment.get("function") or {}).get("name")
            if isinstance(nom, str) and nom:
                self.nom_outil, self.ids_outil = nom, []
        ids = [i for i in (choix.get("token_ids") or []) if isinstance(i, int)]
        if self.nom_outil is not None:
            self.ids_outil.extend(ids)
        contenu = delta.get("content") or ""
        if contenu:
            self.emis += 1
            yield MorceauGeneration(type="token", contenu=contenu)
        yield await self._progression(len(ids) or (1 if contenu or fragments else 0), client)
        if self.emis >= self.plafond > 0:
            logger.warning("Flux vLLM borné à {} tokens : arrêt", self.plafond)
            self.termine = True

    async def _progression(self, jetons: int, client: httpx.AsyncClient) -> MorceauGeneration:
        details: dict[str, Any] = {"jetons": jetons}
        maintenant = time.monotonic()
        if self.nom_outil is not None and maintenant - self.derniere_detok >= self.INTERVALLE_DETOK_S:
            self.derniere_detok = maintenant
            details["outil"] = {"nom": self.nom_outil, "brut": await _detokeniser(client, self.ids_outil)}
        return MorceauGeneration(type="progression", details=details)


def _evenement_json(ligne: str) -> dict[str, Any] | None:
    if not ligne.startswith("data: ") or ligne.strip() == "data: [DONE]":
        return None
    try:
        evenement = json.loads(ligne[len("data: "):])
    except json.JSONDecodeError:
        logger.warning("Événement SSE vLLM illisible, ignoré : {}", ligne[:120])
        return None
    return evenement if isinstance(evenement, dict) else None


async def _detokeniser(client: httpx.AsyncClient, ids: list[int]) -> str:
    """Texte des jetons de l'appel en cours, par l'API de vLLM ; vide si elle refuse (rien n'est bloqué)."""
    if not ids:
        return ""
    try:
        reponse = await client.post(f"{processus_vllm.url_base()}/detokenize", json={"tokens": ids}, timeout=5.0)
        reponse.raise_for_status()
        texte = reponse.json().get("prompt", "")
        return texte if isinstance(texte, str) else ""
    except (httpx.HTTPError, ValueError) as exc:
        logger.debug("Détokénisation vLLM indisponible : {}", exc)
        return ""
