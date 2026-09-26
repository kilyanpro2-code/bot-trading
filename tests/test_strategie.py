"""Tests de la stratégie bête. Lance `pytest` à la racine du projet."""
import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from strategie import propositions, signal_tendance  # noqa: E402


def test_historique_trop_court():
    assert signal_tendance([100.0] * 199) is None


def test_tendance_haussiere():
    assert signal_tendance([float(i) for i in range(1, 251)]) == "haussier"


def test_tendance_baissiere():
    assert signal_tendance([float(i) for i in range(250, 0, -1)]) == "baissier"


def test_propose_un_achat_de_4_pourcent_au_centime_pres():
    props = propositions({"SPY": "haussier"}, {}, D("99999.03"))
    assert len(props) == 1 and props[0].sens == "achat" and props[0].montant == D("3999.96")


def test_propose_une_vente_si_baissier_et_position():
    props = propositions({"SPY": "baissier"}, {"SPY": D("4200")}, D("100000"))
    assert len(props) == 1 and props[0].sens == "vente"


def test_rien_si_deja_dans_le_bon_etat():
    assert propositions({"SPY": "haussier"}, {"SPY": D("4000")}, D("100000")) == []
    assert propositions({"SPY": "baissier"}, {}, D("100000")) == []
