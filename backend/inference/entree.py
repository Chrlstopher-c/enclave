"""Entrée d'une génération : requête et messages de la conversation mis au format des moteurs.

La requête est lue par attributs : la dépendance reste à sens unique, `chat` n'est jamais importé ici.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from loguru import logger

from backend.inference.engines_adapters import superviseur
from backend.inference.engines_adapters.contrat import (
    MessageChat,
    OptionsGeneration,
    PartieContenu,
    PartieImageChemin,
    PartieTexte,
)
from backend.inference.harnais_outils import _sans_appels_outils, reflexion_passee_du_modele
from backend.inference.hygiene_historique import pour_le_modele
from backend.inference.memoire_travail import Segment, budgeter, deplier

if TYPE_CHECKING:
    from backend.outils.contrat import ContexteExecution


def options_depuis(parametres: object) -> OptionsGeneration:
    """Traduit les réglages d'une conversation en options moteur. Un champ absent garde le défaut du moteur."""

    def champ(nom: str) -> Any:
        return getattr(parametres, nom, None)

    top_k = champ("top_k")
    return OptionsGeneration(
        temperature=champ("temperature") if champ("temperature") is not None else 0.7,
        top_p=champ("top_p") if champ("top_p") is not None else 0.95,
        # `0` signifie « désactivé » côté llama.cpp, alors que le contrat moteur exige `>= 1` ou `None`.
        top_k=top_k if isinstance(top_k, int) and top_k >= 1 else None,
        repetition_penalty=champ("penalite_repetition"),
        presence_penalty=champ("penalite_presence"),
        min_p=champ("min_p"),
        max_tokens=champ("max_tokens"),
        stop=list(champ("sequences_arret") or []),
        graine=champ("graine"),
        effort=champ("effort"),
    )


def modele_servi() -> str:
    """Nom du modèle chargé, ou `""` s'il n'y en a pas (un superviseur de test ne l'expose pas)."""
    statut = getattr(superviseur, "statut", None)
    return (statut().modele or "") if callable(statut) else ""


def messages_depuis(
    messages: object, modele: str = "", precedent: list[dict[str, Any]] | None = None,
) -> list[MessageChat]:
    """Messages de la conversation au format des moteurs. Les blocs d'outils passés sont dépliés, les plus récents
    entiers dans un budget (`memoire_travail`) ; les résultats du tour en cours sont ajoutés par la boucle.
    La réflexion passée suit la même règle que la boucle (`reflexion_passee_du_modele`).

    `precedent` : messages EXACTS du tour précédent (`_modele_du_tour`), passés tels quels devant la suite pour
    que le préfixe soit identique à celui que le moteur a en cache. Ils ne sont ni dépliés ni budgetés."""
    lus: list[tuple[Segment, object]] = []
    for message in messages or ():
        role = getattr(message, "role", None)
        contenu = getattr(message, "contenu", None)
        if contenu is None:
            contenu = getattr(message, "content", None)
        if role is None or contenu is None:
            logger.warning("Message ignoré, forme inattendue : {}", type(message).__name__)
            continue
        pieces = getattr(message, "pieces", None) or ()
        lus.extend((segment, pieces if rang == 0 else ()) for rang, segment in enumerate(segments(role, contenu)))
    budgetes = budgeter([segment for segment, _ in lus])
    rendus = [MessageChat(role=segment.role, content=contenu_moteur(segment.contenu, pieces))
              for segment, (_, pieces) in zip(budgetes, lus)]
    deja = [MessageChat.model_validate(message) for message in precedent or ()]
    return reflexion_passee_du_modele([*deja, *rendus], modele)


def segments(role: str, contenu: object) -> list[Segment]:
    """Un message d'assistant est déplié (prose, résultats d'outils) ; les autres restent un seul segment."""
    if not isinstance(contenu, str):
        return [Segment(role, contenu)]  # type: ignore[arg-type] — forme déjà moteur, transmise telle quelle
    if role == "assistant":
        return deplier(_sans_appels_outils(contenu))
    return [Segment(role, pour_le_modele(_sans_appels_outils(contenu)))]


def contenu_moteur(contenu: str, pieces: object) -> str | list[PartieContenu]:
    """`content` du contrat moteur : texte simple sans pièce jointe, liste de parties sinon.

    `content` porte encore des CHEMINS disque (`PartieImageChemin`), jamais du base64 : l'adaptateur encode.
    """
    if not pieces:
        return contenu
    parties: list[PartieContenu] = []
    if contenu:
        parties.append(PartieTexte(text=contenu))
    for piece in pieces:
        chemin = getattr(piece, "chemin", None)
        type_mime = getattr(piece, "type_mime", None)
        if chemin is None or type_mime is None:
            logger.warning("Pièce jointe ignorée, forme inattendue : {}", type(piece).__name__)
            continue
        nom_affiche = getattr(piece, "nom_affiche", None) or ""
        parties.append(PartieImageChemin(chemin=str(chemin), type_mime=type_mime, nom_affiche=nom_affiche))
    return parties if parties else contenu


def outils_demandes(requete: object) -> list[str] | None:
    """Sélection d'outils portée par la requête, ou `None` pour tous. `[]` traverse intact : « aucun outil »."""
    valeur = getattr(requete, "outils_actifs", None)
    if isinstance(valeur, list):
        return [str(nom) for nom in valeur]
    return None


def contexte_execution(requete: object) -> ContexteExecution:
    """Identité de la conversation et racine de son bac, pour l'exécution des outils.

    Le bac est le dossier de la conversation dans `atelier_workspace` (volume partagé avec l'atelier) ; le suffixe
    `<conversation_id>` doit rester aligné sur `bac_a_sable._sous_dossier`.
    """
    from backend.core import get_settings
    from backend.outils.contrat import ContexteExecution

    conversation_id = getattr(requete, "conversation_id", None)
    if not conversation_id:
        raise ValueError("RequeteGeneration sans conversation_id : contrat du port violé.")
    projet = getattr(requete, "projet", None)
    confinee = bool(getattr(requete, "confinee", False))
    if projet:
        from backend.projets import chemin_projet

        return ContexteExecution(conversation_id=conversation_id, racine_bac=chemin_projet(projet), projet=projet,
                                 hybride=bool(getattr(requete, "hybride", False)), confinee=confinee)
    racine = get_settings().atelier_workspace / conversation_id
    return ContexteExecution(conversation_id=conversation_id, racine_bac=racine, confinee=confinee)


def socle_outils_json(hybride: bool = False, conversation_id: str | None = None) -> str:
    """Définitions d'outils sérialisées comme la génération les envoie, pour les compter. Vide si indisponibles."""
    try:
        from backend.outils import format_moteur
        from backend.outils.noms_publics import publier_outils

        outils = publier_outils(format_moteur(None, hybride=hybride, conversation_id=conversation_id))
    except Exception as exc:  # noqa: BLE001 — l'absence d'outils ne doit pas empêcher de mesurer
        logger.debug("Définitions d'outils non mesurables ({}) : socle d'outils compté à vide.", exc)
        return ""
    return json.dumps(outils, ensure_ascii=False)


def taches(contexte: ContexteExecution) -> str:
    """Liste de tâches de la conversation, réinjectée dans un résumé de compaction ; vide si indisponible."""
    from backend.outils import liste_taches

    return liste_taches(contexte.conversation_id)
