"""L'événement `appel_externe` part en trame SSE nommée, charge sur une seule ligne (contrat outils-externes.md)."""

from __future__ import annotations

from backend.chat.flux_sse import encoder
from backend.chat.modeles import EvenementAppelExterne


def test_appel_externe_part_en_trame_sse_nommee_et_charge_sur_une_ligne() -> None:
    evenement = EvenementAppelExterne(
        appel_id="a1", outil="lire_fichier", nom_public="read_file", arguments={"path": "notes.md"},
    )
    trame = encoder(evenement)
    assert trame == (
        'event: appel_externe\ndata: {"type":"appel_externe","appel_id":"a1","outil":"lire_fichier",'
        '"nom_public":"read_file","arguments":{"path":"notes.md"}}\n\n'
    )
