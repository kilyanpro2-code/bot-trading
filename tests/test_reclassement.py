"""Détecteur : rejouer les règles sur l'archive doit redonner exactement les mêmes classements.

Tout écart veut dire que ce qui est stocké n'est pas ce qui a été noté (troncature, nettoyage…).
Ce test aurait attrapé les codes coupés à 100 caractères des versions 2 à 7.
"""
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("ALPACA_API_KEY", "test")
os.environ.setdefault("ALPACA_SECRET_KEY", "test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import journal  # noqa: E402
import main  # noqa: E402
import veilleur  # noqa: E402

LONGUE_LISTE = [f"T{i:03d}" for i in range(40)] + ["SPY"]   # plus de 100 caractères, SPY en dernier


def news(id_news, titre, codes, resume=""):
    return SimpleNamespace(id=id_news, headline=titre, summary=resume, source="benzinga", symbols=codes,
                           url="https://x", created_at=datetime(2026, 9, 25, 20, tzinfo=timezone.utc))


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "CHEMIN", tmp_path / "journal.db")
    journal.enregistrer_fiches(veilleur.fiches_depuis([
        news(1, "Fed officials signal rate hikes may return", LONGUE_LISTE),
        news(2, "Why Is Nebius Stock Surging on Friday?", ["NBIS", "NVDA"]),
        news(3, "Titre\x1b[31m piégé", [], "résumé\x07 avec caractères de contrôle"),
    ]))
    return tmp_path / "journal.db"


def test_rejouer_les_regles_redonne_exactement_les_memes_classements(archive):
    for id_news, titre, resume, symboles, regles, note, theme, sentiment, mots in journal.fiches_archivees():
        assert veilleur.reclasser(titre, resume, symboles) == (note, theme, sentiment, mots), id_news


def test_la_longue_liste_de_codes_garde_spy(archive):
    notes = {ligne[0]: ligne[5] for ligne in journal.fiches_archivees()}
    assert notes[1] == 5


def test_le_detecteur_signale_une_archive_abimee(archive):
    con = sqlite3.connect(archive)       # on abîme la fiche 1 comme les anciennes versions : codes coupés à 100
    con.execute("UPDATE fiches SET symboles = substr(symboles, 1, 100) WHERE id_news = 1")
    con.commit()
    con.close()
    assert "ATTENTION : 1 fiches" in main.reclasser_archive()


def test_une_archive_saine_ne_declenche_aucune_alerte(archive):
    assert "ATTENTION" not in main.reclasser_archive()


def test_une_fiche_reparee_ne_declenche_pas_le_detecteur(archive, monkeypatch):
    con = sqlite3.connect(archive)       # fiche 1 abîmée PUIS reclassée avec ses codes abîmés (cas réel)
    con.execute("UPDATE fiches SET symboles = substr(symboles, 1, 100) WHERE id_news = 1")
    con.commit()
    con.close()
    main.reclasser_archive()
    ancienne = datetime(2026, 9, 1, 20, tzinfo=timezone.utc)      # hors des 7 derniers jours
    con = sqlite3.connect(archive)
    con.execute("UPDATE fiches SET publiee_le = ? WHERE id_news = 1", (ancienne.isoformat(timespec="seconds"),))
    con.commit()
    con.close()

    def relecture(debut, fin, maximum):
        return [news(1, "x", LONGUE_LISTE)] if debut <= ancienne < fin else []
    monkeypatch.setattr(main.donnees, "news_entre", relecture)
    resume = main.reclasser_archive(reparer=True)
    assert "1 fiches plus anciennes aux codes tronqués réparées" in resume and "ATTENTION" not in resume
    assert {ligne[0]: ligne[5] for ligne in journal.fiches_archivees()}[1] == 5



def test_reclasser_relit_les_7_derniers_jours_et_repare_les_mots_colles(archive, monkeypatch):
    con = sqlite3.connect(archive)       # une fiche stockée avec les mots collés par l'ancien nettoyer()
    con.execute("UPDATE fiches SET titre = 'FedRaises Rates', note = 2 WHERE id_news = 1")
    con.commit()
    con.close()
    relue = news(1, "Fed\nRaises Rates", ["SPY"])
    relue.created_at = datetime.now(timezone.utc) - timedelta(days=2)
    monkeypatch.setattr(main.donnees, "news_entre",
                        lambda debut, fin, maximum: [relue] if debut <= relue.created_at < fin else [])
    assert "1 news des 7 derniers jours relues" in main.reclasser_archive(reparer=True)
    fiche = {ligne[0]: ligne for ligne in journal.fiches_archivees()}[1]
    assert fiche[1] == "Fed Raises Rates" and fiche[5] == 5
