"""Les images d'un outil : elément `ImagesGeneration` normalisé depuis le moteur, trame SSE `images` après le résultat."""

from __future__ import annotations

from backend.chat.adaptation_inference import normaliser_element
from backend.chat.flux_sse import encoder
from backend.chat.modeles import EvenementImages
from backend.chat.port_inference import ImagesGeneration

PIECE = {"nom": "capture.png", "mime": "image/png", "base64": "iVBORw=="}


def test_dictionnaire_images_devient_un_element_images() -> None:
    element = normaliser_element({"images": [PIECE]})

    assert element == ImagesGeneration(images=[PIECE])


def test_trame_images_part_nommee_et_charge_sur_une_ligne() -> None:
    trame = encoder(EvenementImages(images=[PIECE]))

    assert trame == (
        'event: images\ndata: {"type":"images","images":[{"nom":"capture.png","mime":"image/png",'
        '"base64":"iVBORw=="}]}\n\n'
    )
