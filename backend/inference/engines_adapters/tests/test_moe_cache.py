"""Réglage `moe_cache_mib` : binaire hotexperts et cache d'experts, sans motif d'experts déportés.

Aucun processus n'est lancé ici : on vérifie seulement la ligne de commande produite.
"""

from __future__ import annotations

from pathlib import Path

from backend.inference.engines_adapters import processus_llama_server as serveur
from backend.inference.engines_adapters.contrat import MoteurSupporte, PlanChargement

BINAIRE_STANDARD = Path("/opt/llama-server/llama-server")
MOTIF_EMBD = "per_layer_token_embd\\.weight=CPU"


def _plan(**champs: object) -> PlanChargement:
    base: dict[str, object] = {
        "moteur": MoteurSupporte.LLAMA_CPP,
        "chemin_modele": "/data/models/qwen4.gguf",
        "couches_gpu": 99,
        "contexte": 100000,
        "batch": 2048,
        "type_kv_cache": "q8_0",
        "flash_attention": True,
    }
    base.update(champs)
    return PlanChargement.model_validate(base)


def _valeur_apres(commande: list[str], option: str) -> str:
    return commande[commande.index(option) + 1]


def test_sans_moe_cache_la_commande_reste_celle_du_binaire_standard() -> None:
    commande = serveur.construire_commande(_plan(), BINAIRE_STANDARD)
    assert commande[0] == str(BINAIRE_STANDARD)
    assert "-cmoe" not in commande
    assert "--moe-cache-mib" not in commande
    assert _valeur_apres(commande, "--override-tensor") == MOTIF_EMBD


def test_sans_moe_cache_les_experts_deportes_gardent_leur_motif() -> None:
    commande = serveur.construire_commande(_plan(experts_deportes=[4, 35]), BINAIRE_STANDARD)
    motif = _valeur_apres(commande, "--override-tensor")
    assert "blk\\.(4|35)\\.ffn_(gate|up|down)_exps" in motif


def test_moe_cache_bascule_sur_hotexperts_avec_cache_et_sans_motif_experts() -> None:
    plan = _plan(moe_cache_mib=6000, experts_deportes=[4, 35])
    commande = serveur.construire_commande(plan, BINAIRE_STANDARD)
    assert commande[0] == str(serveur.CHEMIN_BINAIRE_HOTEXPERTS)
    assert "-cmoe" in commande
    assert _valeur_apres(commande, "--moe-cache-mib") == "6000"
    assert _valeur_apres(commande, "-lm") == "none"
    assert _valeur_apres(commande, "--override-tensor") == MOTIF_EMBD


def test_architecture_recente_prend_le_binaire_recent(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(serveur, "_cles_gguf", lambda _chemin: {"general.architecture": "nemochonk"})
    commande = serveur.construire_commande(_plan(experts_deportes=[3]), BINAIRE_STANDARD)
    assert commande[0] == str(serveur.CHEMIN_BINAIRE_RECENT)
    assert "blk\\.(3)\\.ffn_(gate|up|down)_exps\\.weight=CPU" in _valeur_apres(commande, "--override-tensor")


def test_autre_architecture_garde_le_binaire_standard(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(serveur, "_cles_gguf", lambda _chemin: {"general.architecture": "qwen4exp"})
    assert serveur.construire_commande(_plan(), BINAIRE_STANDARD)[0] == str(BINAIRE_STANDARD)
