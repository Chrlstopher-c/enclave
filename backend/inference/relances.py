"""Les trois relances du harnais. Rien d'autre ne relance un tour.

(a) tour vide ou réflexion seule : une fois, réarmée par un appel joué ;
(b) annonce d'action sans appel : une fois par génération. Le pré-remplissage de l'appel en est le moyen
    quand le moteur le permet, sinon la consigne ;
(c) mode projet : conclure après une modification de code sans exécution depuis : une fois par génération.

Jamais après une question posée à l'utilisateur, ni après `blocked: <raison>` : c'est une fin voulue (1.4).
"""

from __future__ import annotations

import re

from backend.inference import voix
from backend.inference.engines_adapters.contrat import MessageChat
from backend.inference.harnais import PRE_REMPLISSAGE, EtatBoucle
from backend.inference.harnais_outils import _sans_appels_outils, visible
from backend.inference.pre_remplissage import pre_remplir
from backend.inference.reprise import promesse_non_tenue

# Sous ce seuil, le texte visible est tenu pour vide : le modèle n'a fait que réfléchir.
MIN_REPONSE_CARACTERES = 40

CONSIGNE_TOUR_MUET = (
    "Your last turn had no call and no answer, only reasoning the user does not see. Answer now in French "
    "with what you have, or make the call you need with every argument inline."
)
CONSIGNE_ANNONCE = (
    "You announced an action but made no call, so nothing happened. Make the call now, with every argument "
    "inline, or say plainly what blocks you."
)
CONSIGNE_VERIFIER = (
    "You changed code and ran nothing since. Verify before concluding: run the test, the build or the check "
    "that proves it works, then report what it showed."
)

_MARQUES = " *_`»\"\n"
_BLOQUE = re.compile(r"^blocked:", re.IGNORECASE)


# Banc du 25/11/2026 (T5) : « …où se trouve l'API ? Quel framework ? » suivi de « Une fois que tu m'indiques…, je vais
# ajouter… » était pris pour une annonce sans appel, relancé, et le modèle construisait une API inventée. Une question
# dans les dernières lignes suffit : la phrase de politesse qui la suit ne la change pas en promesse.
_LIGNES_FINALES = 6


def fin_voulue(texte: str) -> bool:
    """Le tour finit-il par une question à l'utilisateur, ou par `blocked: <raison>` ?"""
    lignes = [ligne.strip(_MARQUES) for ligne in visible(texte).splitlines() if ligne.strip(_MARQUES)]
    finales = lignes[-_LIGNES_FINALES:]
    if any(ligne.endswith("?") for ligne in finales):
        return True
    return bool(lignes) and _BLOQUE.match(lignes[-1]) is not None


def tour_muet(texte: str) -> bool:
    return len(visible(texte)) < MIN_REPONSE_CARACTERES


def consigne_de_relance(texte: str, etat: EtatBoucle) -> str | None:
    """Relance due à ce tour sans appel, ou `None` : la réponse est finie.

    `PRE_REMPLISSAGE` signifie : relancer l'annonce par pré-remplissage de son appel.
    """
    if not etat.outils_declares or fin_voulue(texte):
        return None
    if tour_muet(texte) and not etat.relance_muet:
        etat.relance_muet = True
        return CONSIGNE_TOUR_MUET
    if promesse_non_tenue(visible(texte)):
        # 2026-11-25 (agar-io) : le pré-remplissage seul ne suffisait pas, le modèle refermait aussitôt sur « Corrigeons : ».
        # Deuxième essai par la voix du harnais, puis on rend la main.
        if not etat.relance_annonce:
            etat.relance_annonce = True
            return PRE_REMPLISSAGE if etat.pre_remplissage_permis else CONSIGNE_ANNONCE
        if not etat.relance_annonce_voix:
            etat.relance_annonce_voix = True
            return CONSIGNE_ANNONCE
    if etat.mode_projet and etat.code_non_verifie and not etat.relance_verif:
        etat.relance_verif = True
        return CONSIGNE_VERIFIER
    return None


def rearmer(etat: EtatBoucle) -> None:
    """Un appel vient d'être joué : le tour avance, les relances (a) et (b) reprennent leur droit.

    2026-11-25 : l'annonce n'avait qu'UN essai pour tout un message de l'utilisateur ; une longue tâche s'arrêtait à la
    deuxième annonce sans appel (« Corrigeons : »). L'anti-boucle borne toujours les répétitions.
    """
    etat.relance_muet = False
    etat.relance_annonce = False
    etat.relance_annonce_voix = False


def relancer(messages: list[MessageChat], texte: str, consigne: str, etat: EtatBoucle) -> list[MessageChat]:
    """Conversation à repasser au moteur : le tour sans appel, puis la voix du harnais."""
    if etat.base_relance is None:
        etat.base_relance = len(messages)
    if consigne != PRE_REMPLISSAGE:
        return [*messages, MessageChat(role="assistant", content=_sans_appels_outils(texte)),
                voix.message(consigne)]
    etat.pre_rempli = True
    etat.texte_pre_rempli = texte
    return pre_remplir(messages, texte)


def retirer_relances(messages: list[MessageChat], etat: EtatBoucle) -> list[MessageChat]:
    """Avant un appel joué, la relance ratée et son pré-remplissage ne restent pas au contexte."""
    base, etat.base_relance = etat.base_relance, None
    if base is not None:
        messages = messages[:base]
    elif etat.pre_rempli:
        messages = messages[:-1]
    etat.pre_rempli = False
    return list(messages)


__all__ = ["CONSIGNE_ANNONCE", "CONSIGNE_TOUR_MUET", "CONSIGNE_VERIFIER", "consigne_de_relance", "fin_voulue",
           "rearmer", "relancer", "retirer_relances", "tour_muet"]
