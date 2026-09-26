"""Tests du journal (base SQLite temporaire, aucune connexion à Alpaca)."""
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.setdefault("ALPACA_API_KEY", "test")
os.environ.setdefault("ALPACA_SECRET_KEY", "test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import journal  # noqa: E402
from veilleur import VERSION_REGLES, Fiche  # noqa: E402

MAINTENANT = datetime.now(timezone.utc)
ANCIEN_SCHEMA = """
CREATE TABLE fiches (id_news INTEGER PRIMARY KEY, publiee_le TEXT, titre TEXT, source TEXT, symboles TEXT,
    note INTEGER, theme TEXT, sentiment TEXT, mots TEXT, url TEXT, lue_le TEXT NOT NULL);
CREATE TABLE etiquettes (id_news INTEGER PRIMARY KEY, importante INTEGER NOT NULL, etiquete_le TEXT NOT NULL);
"""


def fiche(id_news: int, note: int, titre: str | None = None, age=timedelta(hours=1), codes="SPY") -> Fiche:
    publiee = (MAINTENANT - age).isoformat(timespec="seconds")
    return Fiche(id_news, publiee, titre or f"News {id_news}", "benzinga", codes, note,
                 "macro", "neutre", "", "https://x", "résumé")


@pytest.fixture
def base(tmp_path, monkeypatch):
    chemin = tmp_path / "journal.db"
    monkeypatch.setattr(journal, "CHEMIN", chemin)
    return chemin


def test_migration_d_une_base_des_versions_precedentes(base):
    con = sqlite3.connect(base)
    con.executescript(ANCIEN_SCHEMA)
    con.commit()
    con.close()
    journal.enregistrer_fiches([fiche(2, 5)])
    colonnes = {ligne[1] for ligne in sqlite3.connect(base).execute("PRAGMA table_info(etiquettes)")}
    assert {"tirage", "geants"} <= colonnes


def test_un_nom_sql_non_autorise_fait_planter():
    with pytest.raises(ValueError):
        journal._nom_sql("fiches; DROP TABLE fiches")


def test_la_date_de_mise_en_place_des_regles_ne_bouge_plus(base):
    premiere = journal.debut_des_regles("abc12345")
    assert journal.debut_des_regles("abc12345") == premiere


def test_alertes_fraiches_les_plus_proches_de_l_expiration_d_abord(base):
    journal.enregistrer_fiches([fiche(1, 5, age=timedelta(days=2)), fiche(2, 5, age=timedelta(days=6)),
                                fiche(3, 5, age=timedelta(days=9)), fiche(4, 1, age=timedelta(days=1))])
    alertes = journal.alertes_a_etiqueter(VERSION_REGLES, MAINTENANT - timedelta(days=7), 10)
    assert [ligne[0] for ligne in alertes] == [2, 1]      # la 3 est trop vieille, la 4 n'est pas une alerte


def test_le_tirage_inclut_les_news_deja_etiquetees_comme_alertes(base):
    journal.enregistrer_fiches([fiche(1, 5), fiche(2, 1)])
    journal.enregistrer_etiquette(1, True, "alerte", "")
    tirees = {ligne[0]: ligne[4] for ligne in journal.tirage_aleatoire(MAINTENANT - timedelta(days=7), 10)}
    assert tirees == {1: True, 2: False}                  # la 1 est tirée, marquée « déjà étiquetée »


def test_une_news_deja_tiree_au_hasard_ne_l_est_plus(base):
    journal.enregistrer_fiches([fiche(1, 5)])
    journal.enregistrer_etiquette(1, True, "alerte", "")
    journal.marquer_tiree_au_hasard(1)
    assert journal.tirage_aleatoire(MAINTENANT - timedelta(days=7), 10) == []


def test_reetiqueter_garde_le_tirage_d_origine(base):
    journal.enregistrer_fiches([fiche(1, 1)])
    journal.enregistrer_etiquette(1, True, "aleatoire", "NVDA")
    journal.enregistrer_etiquette(1, False, "alerte", "AMD,NVDA")
    (_, importante, tirage, geants, *_), = journal.etiquettes_detaillees()
    assert (importante, tirage, geants) == (False, "aleatoire", "AMD,NVDA")


def test_corriger_une_etiquette_et_tracer_la_correction(base):
    journal.enregistrer_fiches([fiche(1, 1, "Lumen Technologies Intends To Switch"), fiche(2, 1, "Other")])
    journal.enregistrer_etiquette(1, True, None, "")
    assert journal.corriger_etiquette("lumen technologies", False, "NVDA") == ["Lumen Technologies Intends To Switch"]
    assert journal.etiquettes_detaillees()[0][1] is False
    assert any("o -> n" in message for _, niveau, message in journal.derniers_evenements() if niveau == "CORRECTION")


def test_corriger_ne_touche_a_rien_si_plusieurs_titres_correspondent(base):
    journal.enregistrer_fiches([fiche(1, 1, "Earnings Scheduled For Monday"), fiche(2, 1, "Earnings Scheduled For Tuesday")])
    journal.enregistrer_etiquette(1, True, "aleatoire", "")
    journal.enregistrer_etiquette(2, True, "aleatoire", "")
    assert len(journal.corriger_etiquette("Earnings Scheduled", False, "")) == 2
    assert all(ligne[1] for ligne in journal.etiquettes_detaillees())


def test_un_pourcent_dans_le_titre_n_est_pas_un_joker(base):
    journal.enregistrer_fiches([fiche(1, 1, "Stocks Rise 2% On Fed Hopes"), fiche(2, 1, "Stocks Rise 20% In A Week")])
    journal.enregistrer_etiquette(1, True, "aleatoire", "")
    journal.enregistrer_etiquette(2, True, "aleatoire", "")
    assert journal.corriger_etiquette("Stocks Rise 2%", False, "") == ["Stocks Rise 2% On Fed Hopes"]


def test_derniere_verification_des_geants(base):
    assert journal.derniere_verification_geants() is None
    journal.noter("GEANTS", "Liste des géants vérifiée")
    assert journal.derniere_verification_geants() is not None



def test_les_etiquettes_aleatoires_de_la_v8_sont_sorties_une_seule_fois(base):
    con = sqlite3.connect(base)
    con.executescript(ANCIEN_SCHEMA)
    con.execute("ALTER TABLE etiquettes ADD COLUMN tirage TEXT")
    con.execute("INSERT INTO etiquettes VALUES (1, 1, 'x', 'aleatoire')")      # étiquette de la v8
    con.commit()
    con.close()
    assert journal.etiquettes_par_tirage() == {"aleatoire_v8": 1}
    journal.enregistrer_fiches([fiche(2, 1)])
    journal.enregistrer_etiquette(2, True, "aleatoire", "NVDA")                # étiquette de la v8.2
    assert journal.etiquettes_par_tirage() == {"aleatoire_v8": 1, "aleatoire": 1}


def test_une_news_relue_est_mise_a_jour_en_entier(base):
    journal.enregistrer_fiches([fiche(1, 1, "FedRaises Rates", codes="SPY")])
    journal.enregistrer_fiches([fiche(1, 5, "Fed Raises Rates", codes="SPY,QQQ")])
    (_, titre, _, symboles, _, note, *_), = journal.fiches_archivees()
    assert (titre, symboles, note) == ("Fed Raises Rates", "SPY,QQQ", 5)
