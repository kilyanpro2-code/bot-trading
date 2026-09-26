"""Tests du veilleur. Lance `pytest` à la racine du projet."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from veilleur import (MOTS_MACRO, classer, fenetre_de_lecture, fiches_depuis,  # noqa: E402
                      nettoyer, trouver)


# --- Les mots-clés ---------------------------------------------------------------------

def test_fedex_nest_pas_la_fed():
    assert trouver(MOTS_MACRO, "fedex beats earnings estimates") == []


def test_mission_nest_pas_un_echec():
    assert classer("Company completes space mission")[2] == "neutre"


def test_record_low_est_negatif():
    assert classer("TLT ETF Hits Record Low as Treasury Yields Hover Near 5.2%")[2] == "négatif"


def test_nettoyer_retire_les_caracteres_de_controle():
    assert nettoyer("Titre\x1b[31m piégé\x07\n") == "Titre[31m piégé"


# --- La note dépend d'abord de QUI est concerné ----------------------------------------

def test_macro_etiquetee_spy_note_5():
    assert classer("Fed signals rate cuts as inflation cools", "", ["SPY"])[:3] == (5, "macro", "positif")


def test_geant_du_sp500_avec_evenement_note_4():
    assert classer("Analysts downgraded Apple after weak iPhone sales", "", ["AAPL"])[:3] == (4, "géant", "négatif")


def test_geant_sans_evenement_note_3():
    assert classer("Nvidia CEO speaks at developer conference", "", ["NVDA"])[:2] == (3, "géant")


def test_petite_entreprise_note_1_meme_avec_le_mot_inflation():
    assert classer("Retailer says memory inflation hits consumer goods", "", ["COST"])[:2] == (1, "autre")


# --- Tests tirés de TES vraies news du 25/09/2026 ------------------------------------------

def test_vraie_news_fed_de_kansas_city():
    assert classer("Kansas City Fed President Jeffrey Schmid Speaking At KC Event", "", ["SPY"])[:2] == (5, "macro")


def test_vraie_news_loi_sante_mentale_etiquetee_spy():
    titre = "U.S. Senate Passes Bill To Modernize Mental Health Guidance"
    assert classer(titre, "", ["SPY"])[:2] == (2, "général")


def test_vraie_news_obligations_tlt():
    titre = "TLT ETF Hits Record Low as Treasury Yields Hover Near 5.2%: Long-Duration Bond Pain Deepens"
    assert classer(titre, "", ["IEF", "TLT"])[:2] == (3, "marché")


def test_vraie_news_space_force_sans_code():
    titre = "EXCLUSIVE: Space Force Is Taking AI Out of the Lab and Into the Mission"
    assert classer(titre, "acquisition programs", [])[:2] == (1, "divers")


def test_vraie_news_darden():
    titre = "Darden Is Winning Share, but One Analyst Says the Stock Is A"
    assert classer(titre, "earnings", ["DRI", "TXRH"])[:2] == (1, "autre")


def test_vraie_news_bilan_de_marche_sans_code():
    titre = "Costco's Earnings Beat, A 5.18% Treasury Yield, Pricier Oil"
    assert classer(titre, "", [])[:2] == (2, "marché")


# --- Fiches et fenêtre de lecture --------------------------------------------------------

def test_fiches_triees_par_importance():
    news = [
        SimpleNamespace(id=1, headline="Company to host webinar", summary="", source="benzinga",
                        symbols=[], url="https://a", created_at=datetime(2026, 9, 25, 10, tzinfo=timezone.utc)),
        SimpleNamespace(id=2, headline="Fed holds interest rates steady", summary="", source="benzinga",
                        symbols=["SPY"], url="https://b", created_at=datetime(2026, 9, 25, 9, tzinfo=timezone.utc)),
    ]
    fiches = fiches_depuis(news)
    assert [f.id_news for f in fiches] == [2, 1]
    assert fiches[0].note == 5 and fiches[0].symboles == "SPY"


MAINTENANT = datetime(2026, 9, 28, 18, 30, tzinfo=timezone.utc)   # un lundi soir


def test_premiere_veille_lit_24h():
    assert fenetre_de_lecture(MAINTENANT, None) == MAINTENANT - timedelta(hours=24)


def test_deux_veilles_rapprochees_lisent_quand_meme_24h():
    assert fenetre_de_lecture(MAINTENANT, MAINTENANT - timedelta(hours=2)) == MAINTENANT - timedelta(hours=24)


def test_le_lundi_on_rattrape_le_week_end():
    vendredi_soir = MAINTENANT - timedelta(days=3)
    assert fenetre_de_lecture(MAINTENANT, vendredi_soir) == vendredi_soir - timedelta(minutes=5)


def test_jamais_plus_de_4_jours():
    assert fenetre_de_lecture(MAINTENANT, MAINTENANT - timedelta(days=10)) == MAINTENANT - timedelta(days=4)


# --- Un géant ne compte que si le titre le nomme (vraies news du 25/09/2026) -----------

def test_vraie_news_chatbots_cite_micron_en_passant():
    titre = "We Asked 3 AI Chatbots for Next Week's Top Stock Picks. They All Said"
    assert classer(titre, "earnings", ["ACN", "CCL", "MU", "NKE"])[:2] == (1, "autre")


def test_vraie_news_nebius_nest_pas_une_news_nvidia():
    assert classer("Why Is Nebius Stock Surging on Friday?", "", ["CRWV", "IREN", "NBIS", "NVDA"])[:2] == (1, "autre")


def test_vraie_news_micron_est_bien_un_geant():
    titre = "EXCLUSIVE: Micron's AI Earnings Could Break the Old Memory Cycle"
    assert classer(titre, "", ["ASML", "MU", "NVDA"])[:2] == (4, "géant")


def test_vraie_news_tesla_nommee_dans_le_titre():
    assert classer("Tesla Drops New Roadster Teaser Ahead of Oct. 1 Reveal", "", ["ENRD", "MS", "TSLA"])[:2] == (3, "géant")


# --- Version automatique, trous de lecture, codes complets ---------------------------------

from veilleur import VERSION_REGLES, trou_non_lu  # noqa: E402


def test_version_des_regles_est_une_empreinte():
    assert len(VERSION_REGLES) == 8 and int(VERSION_REGLES, 16) >= 0


def test_pas_de_trou_si_la_derniere_veille_est_recente():
    assert trou_non_lu(MAINTENANT, MAINTENANT - timedelta(days=3)) is None
    assert trou_non_lu(MAINTENANT, None) is None


def test_trou_signale_apres_plus_de_4_jours():
    trou = trou_non_lu(MAINTENANT, MAINTENANT - timedelta(days=10))
    assert trou is not None and round(trou.total_seconds() / 86400) == 6


def test_les_codes_sont_stockes_en_entier():
    codes = [f"T{i:03d}" for i in range(40)] + ["SPY"]
    news = SimpleNamespace(id=9, headline="Fed holds rates", summary="", source="b", symbols=codes,
                           url="u", created_at=datetime(2026, 9, 25, tzinfo=timezone.utc))
    fiche = fiches_depuis([news])[0]
    assert fiche.symboles.endswith("SPY") and fiche.note == 5


# --- v8.1 : les 13 géants, les noms dans les titres, l'empreinte sur l'arbre syntaxique -----------

from veilleur import NOMS_AFFICHES, SEUIL, empreinte  # noqa: E402


def test_treize_geants():
    assert len(NOMS_AFFICHES) == 13 and "AMD" in NOMS_AFFICHES and "Eli Lilly" in NOMS_AFFICHES


def test_google_cloud_compte_pour_alphabet():
    assert classer("Google Cloud Signs Multibillion-Dollar Deal", "", ["GOOGL"])[1] == "géant"


def test_metals_rally_ne_compte_pas_pour_meta():
    assert classer("Metals Rally As Dollar Weakens", "", ["META", "GLD"])[1] != "géant"


def test_amd_et_lilly_sont_des_geants():
    assert classer("AMD Beats Earnings Estimates", "", ["AMD"])[:2] == (4, "géant")
    assert classer("Eli Lilly Wins Approval For New Drug", "", ["LLY"])[1] == "géant"


def test_seuil_d_alerte_dans_les_regles():
    assert SEUIL == 4


CODE = '"""Doc A."""\nX = ("fed",)  # commentaire\n\n\ndef f(t):\n    """Doc de f."""\n    return t in X\n'


def test_empreinte_ignore_commentaires_docstrings_et_mise_en_forme():
    autre_forme = '"""Autre doc."""\nX = ( "fed", )\ndef f(t):\n    return t in X\n'
    assert empreinte(CODE) == empreinte(autre_forme) == empreinte(CODE.replace("\n", "\r\n"))


def test_empreinte_change_si_une_regle_change():
    assert empreinte(CODE) != empreinte(CODE.replace('"fed"', '"fomc"'))



# --- v8.2 : nettoyer() ne colle plus les mots -----------------------------------------------

def test_un_saut_de_ligne_ne_colle_pas_les_mots():
    titre = nettoyer("Fed\nRaises Rates")
    assert titre == "Fed Raises Rates" and classer(titre, "", ["SPY"])[0] == 5


def test_une_espace_insecable_ou_une_tabulation_ne_collent_pas_les_mots():
    assert nettoyer("Nvidia\u00a0earnings\tbeat") == "Nvidia earnings beat"


def test_un_resume_colle_ne_fait_plus_perdre_la_note_4():
    assert classer("Apple Reports Results", nettoyer("Quarterly\nearnings beat estimates"), ["AAPL"])[0] == 4
