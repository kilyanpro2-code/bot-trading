"""Tests du coupe-circuit et du contrôle de STOP (aucune connexion à Alpaca)."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("ALPACA_API_KEY", "test")
os.environ.setdefault("ALPACA_SECRET_KEY", "test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import courtier  # noqa: E402
import journal  # noqa: E402
import main  # noqa: E402


@pytest.fixture
def stop(tmp_path, monkeypatch):
    fichier = tmp_path / "STOP"
    monkeypatch.setattr(config, "FICHIER_STOP", fichier)
    monkeypatch.setattr(courtier, "FICHIER_STOP", fichier)
    monkeypatch.setattr(journal, "CHEMIN", tmp_path / "journal.db")
    return fichier


def test_stop_est_cree_meme_si_la_fermeture_plante(stop, monkeypatch):
    def panne():
        raise ConnectionError("réseau coupé")
    monkeypatch.setattr(courtier, "tout_fermer", panne)
    with pytest.raises(SystemExit) as sortie:
        main.declencher_coupe_circuit("test")
    assert sortie.value.code == 2                      # code de sortie différent de 0
    assert stop.exists()                               # le bot reste bloqué
    assert any("COUPE-CIRCUIT INCOMPLET" in message for _, _, message in journal.derniers_evenements())


def test_coupe_circuit_relancable_quand_stop_existe_deja(stop, monkeypatch):
    stop.write_text("ancien déclenchement", encoding="utf-8")
    fermetures = []
    monkeypatch.setattr(courtier, "tout_fermer", lambda: fermetures.append(True))
    main.declencher_coupe_circuit("relance")
    assert fermetures == [True] and stop.exists()


def test_aucun_ordre_ne_part_si_stop_existe(stop):
    stop.write_text("x", encoding="utf-8")
    with pytest.raises(courtier.ArretDUrgence):
        courtier.acheter("SPY", 100.0)
    with pytest.raises(courtier.ArretDUrgence):
        courtier.vendre_tout("SPY")
