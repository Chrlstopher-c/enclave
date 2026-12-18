"""Vision sur llama-server : `--mmproj` dans la ligne de commande, images dans la charge utile.

Aucun processus ni GPU : on vérifie la commande produite et le JSON envoyé au serveur.
"""

from __future__ import annotations

from pathlib import Path

from backend.inference.engines_adapters import processus_llama_server as serveur
from backend.inference.engines_adapters.superviseur import _avec_reserve_vision
from backend.inference.engines_adapters.adaptateur_llama_server import AdaptateurLlamaServer
from backend.inference.engines_adapters.contrat import (
    MessageChat,
    MoteurSupporte,
    OptionsGeneration,
    PartieImageChemin,
    PartieTexte,
    PlanChargement,
)

PROJECTEUR = Path("/data/models/depot/mmproj-Qwen4-35B-A3B-BF16.gguf")
PNG_MINIMAL = bytes.fromhex("89504e470d0a1a0a0000000d49484452")


def _plan() -> PlanChargement:
    return PlanChargement.model_validate({
        "moteur": MoteurSupporte.LLAMA_CPP,
        "chemin_modele": "/data/models/depot/qwen4.gguf",
        "couches_gpu": 99,
        "contexte": 100000,
        "batch": 2048,
        "type_kv_cache": "q8_0",
        "flash_attention": True,
        "moe_cache_mib": 1170,
    })


def _message_image(chemin: Path) -> MessageChat:
    return MessageChat(role="user", content=[
        PartieTexte(text="Regarde ceci"),
        PartieImageChemin(chemin=str(chemin), type_mime="image/png", nom_affiche="capture.png"),
    ])


def test_commande_porte_le_projecteur_en_offload_gpu() -> None:
    commande = serveur.construire_commande(_plan(), Path("/opt/llama-server/llama-server"), PROJECTEUR)

    indice = commande.index("--mmproj")
    assert commande[indice + 1] == str(PROJECTEUR)
    assert "--mmproj-offload" in commande


def test_commande_sans_projecteur_ne_porte_aucun_mmproj() -> None:
    commande = serveur.construire_commande(_plan(), Path("/opt/llama-server/llama-server"), None)

    assert "--mmproj" not in commande
    assert "--mmproj-offload" not in commande


def test_charge_utile_envoie_l_image_en_data_uri_quand_le_projecteur_est_charge(tmp_path: Path) -> None:
    image = tmp_path / "capture.png"
    image.write_bytes(PNG_MINIMAL)
    adaptateur = AdaptateurLlamaServer()
    adaptateur._vision = True

    charge = adaptateur._charge_utile([_message_image(image)], _options(), None)

    partie = charge["messages"][0]["content"][1]
    assert partie["type"] == "image_url"
    assert partie["image_url"]["url"].startswith("data:image/png;base64,")


def test_charge_utile_replie_l_image_en_texte_sans_projecteur(tmp_path: Path) -> None:
    image = tmp_path / "capture.png"
    image.write_bytes(PNG_MINIMAL)
    adaptateur = AdaptateurLlamaServer()

    charge = adaptateur._charge_utile([_message_image(image)], _options(), None)

    contenu = charge["messages"][0]["content"]
    assert isinstance(contenu, str)
    assert "capture.png" in contenu
    assert "image_url" not in str(charge)


def _options() -> OptionsGeneration:
    return OptionsGeneration()


def test_plan_eprouve_execute_avec_un_cache_moins_grand_mais_stocke_intact(tmp_path: Path) -> None:
    (tmp_path / "mmproj-test.gguf").write_bytes(b"\0" * (1024 * 1024))
    plan = _plan().model_copy(update={"chemin_modele": str(tmp_path / "qwen4.gguf"), "moe_cache_mib": 6800})

    execute = _avec_reserve_vision(plan)

    assert execute.moe_cache_mib == 6800 - 513
    assert plan.moe_cache_mib == 6800


def test_plafond_image_impose_au_lancement() -> None:
    """Le plafond par image accompagne le projecteur : c'est lui qui rend les images comptables."""
    from backend.inference.engines_adapters.processus_llama_server import IMAGE_MAX_TOKENS, _arguments_projecteur

    arguments = _arguments_projecteur(Path("/m/mmproj.gguf"))
    assert arguments[arguments.index("--image-max-tokens") + 1] == str(IMAGE_MAX_TOKENS)
    assert _arguments_projecteur(None) == []


def test_plan_eprouve_perd_la_vram_qui_manque_depuis_son_epreuve(tmp_path: Path) -> None:
    plan = _plan().model_copy(update={"chemin_modele": str(tmp_path / "qwen4.gguf"), "moe_cache_mib": 6800})
    mio = 1024 * 1024

    assert _avec_reserve_vision(plan, libre=5000 * mio, epreuve=8000 * mio).moe_cache_mib == 3800
    assert _avec_reserve_vision(plan, libre=9000 * mio, epreuve=8000 * mio).moe_cache_mib == 6800
