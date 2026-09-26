"""Tests de la mesure. Lance `pytest` à la racine du projet."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mesure import GEANTS_AVANT_V81, a_revoir, liste_en_texte, mesurer, wilson  # noqa: E402
from veilleur import CODES_GEANTS  # noqa: E402


def test_fourchette_de_wilson():
    bas, haut = wilson(6, 30)
    assert round(bas, 3) == 0.095 and round(haut, 3) == 0.373


def test_pas_de_fourchette_sans_donnees():
    assert wilson(0, 0) is None


def test_precision_seulement_sur_les_alertes_depuis_les_regles_actuelles():
    etiquettes = [(5, True, "alerte", True)] * 3 + [(5, False, "alerte", True)] \
        + [(5, False, "alerte", False)] * 10          # alertes d'avant ces règles : ignorées
    m = mesurer(etiquettes, alertes_population=6)
    assert m.precision == 3 / 4 and m.alertes == 4 and m.alertes_population == 6


def test_les_rates_ne_se_mesurent_que_sur_le_tirage_aleatoire():
    etiquettes = ([(5, True, "aleatoire", True)] * 3 + [(1, True, "aleatoire", True)] * 2
                  + [(1, False, "aleatoire", False)] * 95 + [(1, True, "alerte", True)] * 7)
    m = mesurer(etiquettes, alertes_population=3)
    assert m.tirees == 100 and m.importantes_tirees == 5 and m.taux_de_rates == 2 / 5


def test_rien_a_mesurer():
    m = mesurer([], alertes_population=0)
    assert m.precision is None and m.taux_de_rates is None and m.part_importantes is None


def test_etiquette_a_revoir_quand_un_geant_entre_dans_la_liste():
    assert a_revoir("AMD,INTC", None, CODES_GEANTS)                 # AMD est entré avec la v8.1
    assert a_revoir("LLY", liste_en_texte(GEANTS_AVANT_V81), CODES_GEANTS)


def test_etiquette_valable_si_la_news_ne_touche_aucun_geant_change():
    assert not a_revoir("NVDA,TSM", None, CODES_GEANTS)             # Nvidia était déjà un géant
    assert not a_revoir("AMD", liste_en_texte(CODES_GEANTS), CODES_GEANTS)
    assert not a_revoir("", None, CODES_GEANTS)
