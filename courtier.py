"""Seul module autorisé à passer des ordres.

paper=True est écrit en dur : ce code ne peut pas toucher un compte réel.
Les données et les ordres utilisent ici la même clé Alpaca : la séparation
des rôles est donc garantie par le code. Aucun autre fichier n'importe
TradingClient, et c'est une règle à garder quand on ajoutera les agents IA.
"""
from decimal import Decimal, InvalidOperation

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest

from config import ALPACA_API_KEY, ALPACA_SECRET_KEY, FICHIER_STOP

_client = TradingClient(ALPACA_API_KEY, ALPACA_SECRET_KEY, paper=True)


class ArretDUrgence(Exception):
    """Un ordre a été demandé alors que le fichier STOP existe."""


def _verifier_stop() -> None:
    # Vérifié juste avant CHAQUE envoi, pas seulement au début de la réunion : sinon une réunion
    # déjà lancée au moment du coupe-circuit pourrait encore passer un ordre (faille TOCTOU :
    # vérifié à un instant, utilisé plus tard).
    if FICHIER_STOP.exists():
        raise ArretDUrgence("fichier STOP présent : ordre annulé")


def _montant(texte) -> Decimal:
    """Alpaca envoie les montants en texte : on les convertit directement en Decimal, sans passer par float.

    Une valeur absente ou illisible devient NaN, que le risk manager refusera (jamais 0, qui fausserait
    les calculs sans prévenir).
    """
    if texte is None:
        return Decimal("NaN")
    try:
        return Decimal(str(texte))
    except InvalidOperation:
        return Decimal("NaN")


def lire_capital() -> tuple[Decimal, Decimal]:
    """Renvoie (capital actuel, capital à la clôture de la veille)."""
    compte = _client.get_account()
    return _montant(compte.equity), _montant(compte.last_equity)


def lire_positions() -> dict[str, Decimal]:
    """Renvoie {symbole: valeur de marché en dollars}."""
    return {p.symbol: _montant(p.market_value) for p in _client.get_all_positions()}


def marche_ouvert() -> bool:
    return bool(_client.get_clock().is_open)


def acheter(symbole: str, montant: Decimal) -> str:
    _verifier_stop()
    ordre = _client.submit_order(MarketOrderRequest(
        symbol=symbole,
        # La bibliothèque d'Alpaca attend un float : conversion au tout dernier moment, arrondie au centime.
        notional=float(Decimal(montant).quantize(Decimal("0.01"))),
        side=OrderSide.BUY,
        time_in_force=TimeInForce.DAY,
    ))
    return str(ordre.id)


def vendre_tout(symbole: str) -> str:
    _verifier_stop()
    return str(_client.close_position(symbole).id)


def tout_fermer() -> None:
    # Jamais bloqué par STOP : c'est le coupe-circuit lui-même qui l'appelle.
    # Bourse fermée, les ordres de fermeture partent à l'ouverture suivante.
    _client.close_all_positions(cancel_orders=True)
