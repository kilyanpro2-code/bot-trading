"""Le README doit dire la même chose que le code : la prochaine dérive fera échouer pytest."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from mesure import DEFINITION_O, REGLE_DU_DOUTE  # noqa: E402
from veilleur import NOMS_AFFICHES, SEUIL  # noqa: E402
from risque import (MONTANT_MAX_ORDRE, NB_ORDRES_MAX_JOUR, NB_POSITIONS_MAX,  # noqa: E402
                    PART_MAX_PAR_LIGNE, PERTE_MAX_JOUR, SYMBOLES_AUTORISES)

README = (RACINE / "README.md").read_text(encoding="utf-8")


def test_readme_contient_la_definition_du_o():
    assert DEFINITION_O in README


def test_readme_contient_le_seuil_d_alerte():
    assert f"note ≥ {SEUIL}" in README


def test_readme_contient_les_limites_du_risk_manager():
    attendues = [
        f"Liste blanche : {', '.join(sorted(SYMBOLES_AUTORISES))}",
        f"Maximum par ligne : {(PART_MAX_PAR_LIGNE * 100).normalize():f} % du capital",
        f"Maximum par ordre : {MONTANT_MAX_ORDRE:,.0f} $".replace(",", " "),
        f"Positions ouvertes au maximum : {NB_POSITIONS_MAX}",
        f"Ordres par jour au maximum : {NB_ORDRES_MAX_JOUR}",
        f"Perte du jour qui déclenche le coupe-circuit : {(PERTE_MAX_JOUR * 100).normalize():f} %",
    ]
    manquantes = [ligne for ligne in attendues if ligne not in README]
    assert manquantes == []


def test_readme_contient_la_liste_des_geants():
    assert f"Géants ({len(NOMS_AFFICHES)}) : {', '.join(NOMS_AFFICHES)}" in README


def test_readme_contient_la_regle_du_doute():
    assert REGLE_DU_DOUTE in README
