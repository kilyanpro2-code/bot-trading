"""Stratégie bête de test : moyenne mobile 50 jours contre 200 jours.

Elle sert uniquement à faire tourner la tuyauterie. Elle ne passe AUCUN ordre :
elle propose, le risk manager décide. Les agents IA prendront sa place ensuite.
"""
from decimal import Decimal

from risque import Proposition

SYMBOLES = ["SPY"]
ALLOCATION = Decimal("0.04")   # 4 % du capital, sous la limite de 5 % du risk manager
CENTIME = Decimal("0.01")


def moyenne(valeurs: list[float]) -> float:
    return sum(valeurs) / len(valeurs)


def signal_tendance(clotures: list[float]) -> str | None:
    """'haussier' si MM50 > MM200, 'baissier' sinon, None si historique trop court."""
    if len(clotures) < 200:
        return None
    return "haussier" if moyenne(clotures[-50:]) > moyenne(clotures[-200:]) else "baissier"


def propositions(signaux: dict[str, str | None], positions: dict[str, Decimal],
                 capital: Decimal) -> list[Proposition]:
    props = []
    for symbole, signal in signaux.items():
        detenu = symbole in positions
        if signal == "haussier" and not detenu:
            props.append(Proposition(symbole, "achat", (capital * ALLOCATION).quantize(CENTIME), "MM50 > MM200"))
        elif signal == "baissier" and detenu:
            props.append(Proposition(symbole, "vente", positions[symbole], "MM50 < MM200"))
    return props
