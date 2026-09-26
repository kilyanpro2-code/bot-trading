"""Règles de sécurité vérifiées automatiquement."""
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def test_seul_courtier_py_touche_au_client_de_trading():
    fichiers = list(RACINE.glob("*.py")) + list((RACINE / "tests").glob("*.py"))
    fautifs = [f.name for f in fichiers
               if f.name not in ("courtier.py", "test_securite.py")
               and "TradingClient" in f.read_text(encoding="utf-8")]
    assert fautifs == []


def test_le_courtier_reste_en_paper():
    code = (RACINE / "courtier.py").read_text(encoding="utf-8")
    assert "paper=True" in code and "paper=False" not in code
