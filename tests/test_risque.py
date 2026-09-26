"""Tests du risk manager, en Decimal. Lance `pytest` à la racine du projet.

Chaque limite a son test, y compris les cas PILE à la limite : dans la réalité, ces filets ne
servent presque jamais, donc c'est aux tests de les exercer.
"""
import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from risque import EtatCompte, Proposition, donnees_valides, valider, verifier_coupe_circuit  # noqa: E402


def etat(**modifs) -> EtatCompte:
    base = dict(capital=D("100000"), capital_veille=D("100000"), positions={},
                marche_ouvert=True, ordres_du_jour=0)
    base.update(modifs)
    return EtatCompte(**base)


def achat(montant="4000", symbole="SPY") -> Proposition:
    return Proposition(symbole, "achat", D(montant), "test")


# --- 5 % du capital par ligne ---
def test_achat_normal_accepte():
    assert valider(achat(), etat())[0]


def test_pile_5_pourcent_accepte():
    assert valider(achat("5000"), etat())[0]


def test_un_centime_au_dessus_de_5_pourcent_refuse():
    assert not valider(achat("5000.01"), etat())[0]


def test_renforcement_qui_depasse_la_limite_refuse():
    assert not valider(achat("2000"), etat(positions={"SPY": D("4000")}))[0]


# --- 10 000 $ par ordre ---
def test_pile_10000_dollars_accepte():
    assert valider(achat("10000"), etat(capital=D("1000000"), capital_veille=D("1000000")))[0]


def test_10000_dollars_et_un_centime_refuse():
    assert not valider(achat("10000.01"), etat(capital=D("1000000"), capital_veille=D("1000000")))[0]


def test_montants_aberrants_refuses_sans_planter():
    for montant in ("0", "-100", "NaN", "Infinity", "-Infinity"):
        assert not valider(achat(montant), etat())[0], montant


def test_un_montant_float_est_converti_sans_erreur():
    assert valider(Proposition("SPY", "achat", 4000.0, "test"), etat())[0]


# --- liste blanche, sens, marché fermé ---
def test_symbole_hors_liste_refuse():
    assert not valider(achat(symbole="GME"), etat())[0]


def test_sens_inconnu_refuse():
    assert not valider(Proposition("SPY", "short", D("1000"), "test"), etat())[0]


def test_marche_ferme_refuse():
    assert not valider(achat(), etat(marche_ouvert=False))[0]


# --- 10 ordres par jour ---
def test_dixieme_ordre_du_jour_accepte():
    assert valider(achat(), etat(ordres_du_jour=9))[0]


def test_onzieme_ordre_du_jour_refuse():
    assert not valider(achat(), etat(ordres_du_jour=10))[0]


# --- 5 positions ---
def test_cinquieme_position_acceptee():
    quatre = {s: D("1000") for s in ("A", "B", "C", "D")}
    assert valider(achat(), etat(positions=quatre))[0]


def test_sixieme_position_refusee():
    cinq = {s: D("1000") for s in ("A", "B", "C", "D", "E")}
    assert not valider(achat(), etat(positions=cinq))[0]


# --- ventes ---
def test_vente_a_decouvert_refusee():
    assert not valider(Proposition("SPY", "vente", D("1000"), "test"), etat())[0]


def test_vente_dune_position_detenue_acceptee():
    assert valider(Proposition("SPY", "vente", D("4000"), "test"), etat(positions={"SPY": D("4000")}))[0]


# --- perte du jour : une perte qui ATTEINT 2 % déclenche ---
def test_perte_pile_2_pourcent_declenche():
    assert verifier_coupe_circuit(etat(capital=D("98000")))[0]


def test_perte_de_1_99_pourcent_ne_declenche_pas():
    assert not verifier_coupe_circuit(etat(capital=D("98010")))[0]


def test_perte_de_1_pourcent_ne_declenche_pas():
    assert not verifier_coupe_circuit(etat(capital=D("99000")))[0]


# --- données invalides : aucun ordre, et jamais de coupe-circuit sur une donnée fausse ---
CAS_INVALIDES = [
    dict(capital=D("NaN")), dict(capital=D("Infinity")), dict(capital=D("0")), dict(capital=D("-5")),
    dict(capital_veille=D("0")), dict(capital_veille=D("NaN")), dict(capital_veille=D("-1")),
    dict(positions={"SPY": D("NaN")}), dict(positions={"SPY": D("-100")}),
]


def test_chaque_donnee_invalide_est_detectee():
    for cas in CAS_INVALIDES:
        assert not donnees_valides(etat(**cas))[0], cas


def test_donnee_invalide_bloque_tous_les_ordres():
    for cas in CAS_INVALIDES:
        assert not valider(achat(), etat(**cas))[0], cas


def test_donnee_invalide_ne_declenche_jamais_le_coupe_circuit():
    for cas in CAS_INVALIDES:          # dont capital de la veille à 0 : pas de division par zéro
        assert not verifier_coupe_circuit(etat(**cas))[0], cas
