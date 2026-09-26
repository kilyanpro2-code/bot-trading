"""Tests de la réunion et de la séance d'étiquetage (faux courtier, aucune connexion à Alpaca)."""
import builtins
import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

os.environ.setdefault("ALPACA_API_KEY", "test")
os.environ.setdefault("ALPACA_SECRET_KEY", "test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import courtier  # noqa: E402
import donnees  # noqa: E402
import journal  # noqa: E402
import main  # noqa: E402
from veilleur import VERSION_REGLES, Fiche  # noqa: E402

MAINTENANT = datetime.now(timezone.utc)


@pytest.fixture
def bot(tmp_path, monkeypatch):
    """Un faux compte : les achats « s'exécutent » tout de suite dans les positions."""
    monkeypatch.setattr(journal, "CHEMIN", tmp_path / "journal.db")
    monkeypatch.setattr(config, "FICHIER_STOP", tmp_path / "STOP")
    monkeypatch.setattr(courtier, "FICHIER_STOP", tmp_path / "STOP")
    compte = {"capital": (D("100000"), D("100000")), "positions": {}, "envoyes": [], "fermetures": []}

    def acheter(symbole, montant):
        compte["envoyes"].append(symbole)
        compte["positions"][symbole] = montant
        return "id-simule"

    monkeypatch.setattr(courtier, "lire_capital", lambda: compte["capital"])
    monkeypatch.setattr(courtier, "lire_positions", lambda: dict(compte["positions"]))
    monkeypatch.setattr(courtier, "marche_ouvert", lambda: True)
    monkeypatch.setattr(courtier, "acheter", acheter)
    monkeypatch.setattr(courtier, "tout_fermer", lambda: compte["fermetures"].append(True))
    monkeypatch.setattr(donnees, "clotures_journalieres", lambda s, nb_jours=400: [float(i) for i in range(1, 260)])
    monkeypatch.setattr(main, "veille", lambda afficher=False: None)
    return compte


def test_deux_reunions_le_meme_jour_la_deuxieme_ne_passe_aucun_ordre(bot):
    main.reunion()      # réunion de rattrapage (PC rallumé en pleine séance)
    main.reunion()      # réunion normale de 20h30
    assert bot["envoyes"] == ["SPY"]


def test_capital_de_la_veille_a_zero_bloque_tout_sans_planter_ni_liquider(bot):
    bot["capital"] = (D("100000"), D("0"))
    main.reunion()
    assert bot["envoyes"] == [] and bot["fermetures"] == [] and not config.FICHIER_STOP.exists()
    assert any("Données invalides" in message for _, _, message in journal.derniers_evenements())


def test_capital_illisible_bloque_tout_sans_liquider(bot):
    bot["capital"] = (D("NaN"), D("100000"))
    main.reunion()
    assert bot["envoyes"] == [] and bot["fermetures"] == []


def fiche(id_news, note, codes="SPY", age=timedelta(hours=1)):
    return Fiche(id_news, (MAINTENANT - age).isoformat(timespec="seconds"), f"News {id_news}", "benzinga",
                 codes, note, "macro", "neutre", "", "u", "résumé")


def test_seance_complete(bot, monkeypatch):
    monkeypatch.setattr(main, "TIRAGE_PAR_SEANCE", 0)             # d'abord sans tirage au hasard
    # Règles en place depuis 2 jours : les alertes publiées depuis font partie de la population
    monkeypatch.setattr(journal, "debut_des_regles", lambda regles: MAINTENANT - timedelta(days=2))
    journal.enregistrer_fiches([
        fiche(1, 5, age=timedelta(minutes=1)),                     # alerte déjà étiquetée
        fiche(2, 5, age=timedelta(minutes=1)),                     # alerte fraîche, depuis ces règles
        fiche(3, 1, codes="AMD", age=timedelta(days=1)),           # étiquetée avant la v8.1 : AMD est entré
        fiche(4, 1, codes="AMD", age=timedelta(days=10)),          # pareil, mais trop vieille pour être reposée
    ])
    journal.enregistrer_etiquette(1, True, "alerte", "")
    journal.enregistrer_etiquette(3, False, None, None)
    journal.enregistrer_etiquette(4, False, None, None)
    seance = {ligne[0]: ligne[4] for ligne in main.composer_seance(MAINTENANT)}
    assert seance == {3: None, 2: "alerte"}


def test_une_news_deja_etiquetee_tiree_au_hasard_est_marquee_quand_la_seance_l_atteint(bot, monkeypatch):
    monkeypatch.setattr(main, "TIRAGE_PAR_SEANCE", 100)
    journal.enregistrer_fiches([fiche(1, 5), fiche(2, 1)])
    journal.enregistrer_etiquette(1, True, "alerte", "")
    seance = {ligne[0]: (ligne[4], ligne[5]) for ligne in main.composer_seance(MAINTENANT)}
    assert seance == {1: ("aleatoire", "marquer"), 2: ("aleatoire", "demander")}
    assert journal.etiquettes_detaillees()[0][2] == "alerte"       # rien n'est marqué à la composition


def seance_ordonnee(monkeypatch, reponses):
    """Séance avec un ordre d'affichage imposé (id décroissant) et des réponses simulées."""
    monkeypatch.setattr(main.random, "shuffle", lambda l: l.sort(key=lambda ligne: -ligne[0]))
    suite = iter(reponses)
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(suite))
    main.etiqueter()


def test_une_seance_interrompue_ne_marque_que_les_news_deja_atteintes(bot, monkeypatch):
    monkeypatch.setattr(main, "TIRAGE_PAR_SEANCE", 100)
    journal.enregistrer_fiches([fiche(i, 5 if i <= 5 else 1, codes="SPY" if i <= 5 else "XYZ") for i in range(1, 21)])
    for i in range(1, 6):                                          # les 5 alertes sont déjà étiquetées
        journal.enregistrer_etiquette(i, True, "alerte", "")
    seance_ordonnee(monkeypatch, ["n", "q"])                        # une réponse, puis on arrête
    tirees = [e for e in journal.etiquettes_detaillees() if e[2] == "aleatoire"]
    assert len(tirees) == 1                                         # seule la news atteinte entre dans le tirage


def test_passer_n_existe_plus(bot, monkeypatch):
    monkeypatch.setattr(main, "TIRAGE_PAR_SEANCE", 100)
    journal.enregistrer_fiches([fiche(1, 1, codes="XYZ")])
    seance_ordonnee(monkeypatch, ["p", "n"])                        # « p » est refusé, la question est reposée
    assert journal.etiquettes_detaillees()[0][1] is False


def test_une_etiquette_a_revoir_tiree_au_hasard_est_reposee_puis_marquee(bot, monkeypatch):
    monkeypatch.setattr(main, "TIRAGE_PAR_SEANCE", 100)
    journal.enregistrer_fiches([fiche(3, 1, codes="AMD")])
    journal.enregistrer_etiquette(3, False, None, None)             # donnée avant la v8.1 : AMD est entré
    seance_ordonnee(monkeypatch, ["o"])
    (_, importante, tirage, geants, *_), = journal.etiquettes_detaillees()
    assert importante is True and tirage == "aleatoire" and "AMD" in geants


def test_une_erreur_du_courtier_est_tracee_et_la_veille_tourne(bot, monkeypatch):
    veilles = []
    monkeypatch.setattr(main, "veille", lambda afficher=False: veilles.append(True))

    def panne(symbole, montant):
        raise ConnectionError("délai dépassé")
    monkeypatch.setattr(courtier, "acheter", panne)
    main.reunion()
    assert veilles == [True]
    assert any("erreur du courtier" in message for _, _, message in journal.derniers_evenements())
