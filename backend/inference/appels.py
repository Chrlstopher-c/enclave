"""Appels d'outils d'un tour : repérage dans le texte, exécution, résultats rendus au modèle et au flux.

Un résultat rendu au modèle est un message `tool`, contenu nu. Les notes de l'anti-boucle partent APRÈS
tous les résultats du tour, en voix `[harness]`, jamais dans un résultat.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import uuid
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

from loguru import logger

from backend.inference import anti_boucle, externes, voix
from backend.inference.activite import Ecriture
from backend.inference.engines_adapters.contrat import MessageChat, PartieContenu, PartieImageChemin, PartieTexte
from backend.inference.harnais import OUTILS_ECRITURE, OUTILS_EXECUTION, EtatBoucle
from backend.inference.harnais_outils import (
    BALISE_ENTREE_FERMANTE,
    BALISE_ENTREE_OUVRANTE,
    BALISE_OUTIL_FERMANTE,
    BALISE_OUTIL_OUVRANTE,
    BALISE_SORTIE_ECHEC,
    BALISE_SORTIE_FERMANTE,
    BALISE_SORTIE_OUVRANTE,
    _annonce,
)

from backend.outils.noms_publics import PUBLIC

if TYPE_CHECKING:
    from pathlib import Path

    from backend.outils.contrat import ContexteExecution


def texte_appel(appel: dict[str, Any]) -> tuple[str, Any]:
    """Nom et arguments d'un appel, quelle que soit la forme rendue par le gabarit du modèle."""
    fonction = appel.get("function")
    if isinstance(fonction, dict):
        return str(fonction.get("name", "")), fonction.get("arguments", "")
    return str(appel.get("name", "")), appel.get("arguments", "")


def appels_demandes(texte: str) -> list[dict[str, Any]]:
    """Appels d'outils repérés dans ce que le modèle vient d'écrire.

    Lus dans le texte reçu : avec le gabarit natif d'un GGUF, llama-cpp-python ne remplit pas `tool_calls`
    et le modèle émet `<tool_call>{…}</tool_call>` au fil du flux.
    """
    from backend.inference.engines_adapters.adaptateur_llama_cpp import _appels_dans_le_texte
    from backend.outils.noms_publics import interne

    appels = []
    for appel in _appels_dans_le_texte(texte):
        nom, arguments = texte_appel(appel)
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments) if arguments.strip() else {}
            except json.JSONDecodeError:
                pass  # illisible : le registre le dira au modèle
        nom, arguments = interne(nom, arguments)
        appels.append({"type": "function", "function": {"name": nom, "arguments": arguments}})
    return appels


def _id_appel(etat: EtatBoucle, rang: int) -> str:
    """Identifiant qui relie un appel à son résultat ; unique dans la génération (tour, rang)."""
    return f"appel-{etat.tours_faits}-{rang}"


def appels_natifs(appels: list[dict[str, Any]], etat: EtatBoucle) -> list[dict[str, Any]]:
    """Appels du tour au format OpenAI, que le gabarit rend dans la syntaxe d'appel native du modèle."""
    natifs = []
    for rang, appel in enumerate(appels):
        nom, arguments = texte_appel(appel)
        brut = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
        natifs.append({"id": _id_appel(etat, rang), "type": "function", "function": {"name": nom, "arguments": brut}})
    return natifs


def bloc_sortie(texte: str, succes: bool) -> str:
    """Sortie d'un appel, portant son ISSUE dans la balise. Écrite une fois l'issue connue."""
    ouvrante = BALISE_SORTIE_OUVRANTE if succes else BALISE_SORTIE_ECHEC
    return f"{ouvrante}{texte}{BALISE_SORTIE_FERMANTE}{BALISE_OUTIL_FERMANTE}\n\n"


def maj_verification(etat: EtatBoucle, nom: str, succes: bool) -> None:
    """Une modification réussie appelle une vérification ; toute commande la rend."""
    if succes and nom in OUTILS_ECRITURE:
        etat.code_non_verifie = True
    if nom in OUTILS_EXECUTION:
        etat.code_non_verifie = False


async def jouer_appels(
    appels: list[dict[str, Any]], messages: list[MessageChat], contexte: ContexteExecution, etat: EtatBoucle,
) -> AsyncIterator[dict[str, Any]]:
    """Exécute les appels d'un tour et met l'état de conduite à jour."""
    async for etape in executer_appels(appels, messages, contexte, etat):
        if isinstance(etape.get("texte"), str):
            yield {"texte": etape["texte"]}
        if "activite" in etape:
            yield {"activite": etape["activite"]}
        if "appel_externe" in etape:
            yield {"appel_externe": etape["appel_externe"]}
        if etape.get("images"):
            yield {"images": etape["images"]}
        if etape.get("succes"):
            etat.aboutis += 1
        if etape.get("nom") == "suivre_taches" and etape.get("succes"):
            async for instantane in _taches_mises_a_jour(contexte, etat):
                yield instantane


async def _taches_mises_a_jour(contexte: ContexteExecution, etat: EtatBoucle) -> AsyncIterator[dict[str, Any]]:
    from backend.outils import taches_detaillees, taches_ouvertes

    etat.taches_ouvertes = taches_ouvertes(contexte.conversation_id)
    etat.activite.taches = taches_detaillees(contexte.conversation_id)
    yield {"activite": etat.activite.instantane(force=True)}


def evenement_externe(appel_id: str, nom: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Charge de l'événement `appel_externe` : ce que Noctis doit exécuter pour cet appel."""
    return {"type": "appel_externe", "appel_id": appel_id, "outil": nom, "nom_public": PUBLIC.get(nom, nom),
            "arguments": arguments}


async def executer_appels(
    appels: list[dict[str, Any]], messages: list[MessageChat], contexte: ContexteExecution, etat: EtatBoucle,
) -> AsyncIterator[dict[str, Any]]:
    """Exécute les appels demandés, en annonçant chacun dans le flux, et enrichit la conversation."""
    from backend.outils.registre import preparer_externe, rendre_resultat_externe

    notes: list[str] = []
    for rang, appel in enumerate(appels):
        nom, arguments = texte_appel(appel)
        # L'entrée part AVANT l'exécution : c'est ce qui rend l'attente lisible plutôt que muette.
        yield {"texte": f"{BALISE_OUTIL_OUVRANTE}{BALISE_ENTREE_OUVRANTE}{_annonce(nom, arguments)}"
                        f"{BALISE_ENTREE_FERMANTE}"}
        etat.activite.execution(nom)
        yield {"activite": etat.activite.instantane(force=True)}
        if externes.est_externe(contexte.conversation_id, nom):
            # Outil délégué ou externe : EchoHub ne l'exécute jamais, il attend le résultat posté par Noctis.
            nom, arguments = preparer_externe(nom, arguments)
            appel_id = uuid.uuid4().hex
            futur = externes.ouvrir(contexte.conversation_id, appel_id, nom, PUBLIC.get(nom, nom), arguments)
            yield {"appel_externe": evenement_externe(appel_id, nom, arguments)}
            texte, succes = await externes.attendre(contexte.conversation_id, appel_id, futur)
            texte = rendre_resultat_externe(texte, contexte)
        else:
            texte, succes = await executer_un(nom, arguments, contexte)
            maj_verification(etat, nom, succes)
        note = anti_boucle.observer(etat.repetition, nom, arguments, texte, succes, nom in OUTILS_ECRITURE)
        if note is not None:
            notes.append(note)
        etat.dernier_succes = succes
        rendu = anti_boucle.renvoi_resultat(etat.repetition, nom, texte)
        yield {"texte": bloc_sortie(texte, succes), "succes": succes, "nom": nom,
               "images": images_pour_fil(contexte)}
        # Rôle `tool`, contenu nu : le gabarit l'enveloppe dans `<tool_response>`.
        messages.append(MessageChat(role="tool", content=rendu, tool_call_id=_id_appel(etat, rang)))
        messages.extend(images_du_tour(contexte, nom))
    messages.extend(voix.message(note) for note in notes)


# Même limite que les images jointes par Chris (3 Mo) : le fil de Noctis et le modèle ne prennent pas plus grand.
TAILLE_IMAGE_MAX = 3_000_000


def images_retenues(contexte: ContexteExecution) -> list[Path]:
    """Images produites par l'appel en cours, celles de 3 Mo au plus."""
    retenues: list[Path] = []
    for chemin in contexte.images_produites:
        try:
            taille = chemin.stat().st_size
        except OSError as exc:
            logger.warning("Image produite illisible ({}) : {}", chemin.name, exc)
            continue
        if taille <= TAILLE_IMAGE_MAX:
            retenues.append(chemin)
        else:
            logger.warning("Image produite trop grosse ({} octets), ni fil ni modèle : {}", taille, chemin.name)
    return retenues


def images_pour_fil(contexte: ContexteExecution) -> list[dict[str, str]]:
    """Images de l'appel en pièces `{nom, mime, base64}` : le fil de Noctis les range comme celles de Chris."""
    pieces: list[dict[str, str]] = []
    for chemin in images_retenues(contexte):
        try:
            octets = chemin.read_bytes()
        except OSError as exc:
            logger.warning("Image produite non lue ({}) : {}", chemin.name, exc)
            continue
        pieces.append({"nom": chemin.name, "mime": _mime(chemin), "base64": base64.b64encode(octets).decode("ascii")})
    return pieces


def images_du_tour(contexte: ContexteExecution, nom: str) -> list[MessageChat]:
    """Images produites par l'appel qui vient de tourner, rendues dans un message user juste après son résultat.

    Le message `tool` reste du texte pur : c'est le message user suivant qui porte l'image. La liste de
    l'appel est vidée, pour ne jamais rendre deux fois la même image.
    """
    if not contexte.images_produites:
        return []
    parties: list[PartieContenu] = [PartieTexte(text=f"Image produite par l'outil {nom} :")]
    for chemin in images_retenues(contexte):
        parties.append(PartieImageChemin(chemin=str(chemin), type_mime=_mime(chemin), nom_affiche=chemin.name))
    contexte.images_produites.clear()
    return [MessageChat(role="user", content=parties)] if len(parties) > 1 else []


def _mime(chemin: Path) -> str:
    return mimetypes.guess_type(chemin.name)[0] or "image/png"


async def executer_un(nom: str, arguments: Any, contexte: ContexteExecution) -> tuple[str, bool]:
    """Un appel : texte rendu à l'écran et au modèle, et son succès."""
    from backend.outils import executer

    resultat = await executer(nom, arguments, contexte)
    return resultat.texte, resultat.succes


def ecriture_anticipee(contexte: ContexteExecution) -> Ecriture:
    """Écrit un fichier d'une écriture groupée dès qu'il est complet, par l'outil réel `ecrire_fichier`.

    L'appel entier réécrira le même contenu à son exécution : l'écriture anticipée ne remplace rien, elle
    garantit seulement qu'un plantage au milieu d'un long appel ne perd pas ce qui était fini.
    """
    async def ecrire(chemin: str, contenu: str) -> None:
        from backend.outils import executer

        try:
            resultat = await executer("ecrire_fichier", {"chemin": chemin, "contenu": contenu}, contexte)
            logger.info("Écriture anticipée de {} : {}", chemin, "ok" if resultat.succes else resultat.texte[:120])
        except Exception as exc:  # noqa: BLE001 — l'appel complet réessaiera ; ne jamais casser le flux
            logger.warning("Écriture anticipée de {} impossible : {}", chemin, exc)

    return ecrire


__all__ = ["appels_demandes", "appels_natifs", "bloc_sortie", "ecriture_anticipee", "executer_appels",
           "jouer_appels", "maj_verification", "texte_appel"]
