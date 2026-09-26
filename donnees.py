"""Données de marché en lecture seule, via Alpaca : prix journaliers et news."""
from datetime import datetime, timedelta, timezone

from alpaca.data.enums import Adjustment, DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.historical.news import NewsClient
from alpaca.data.requests import NewsRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from config import ALPACA_API_KEY, ALPACA_SECRET_KEY

_client = StockHistoricalDataClient(ALPACA_API_KEY, ALPACA_SECRET_KEY)
_news = NewsClient(ALPACA_API_KEY, ALPACA_SECRET_KEY)


def clotures_journalieres(symbole: str, nb_jours: int = 400) -> list[float]:
    """Clôtures des ~400 derniers jours calendaires (assez pour une MM200)."""
    requete = StockBarsRequest(
        symbol_or_symbols=symbole,
        timeframe=TimeFrame.Day,
        start=datetime.now(timezone.utc) - timedelta(days=nb_jours),
        adjustment=Adjustment.ALL,   # corrige splits et dividendes
        feed=DataFeed.IEX,           # flux inclus dans l'offre gratuite
    )
    return [barre.close for barre in _client.get_stock_bars(requete)[symbole]]


def news_depuis(depuis: datetime, maximum: int) -> list:
    """Les news du marché publiées depuis `depuis` (Benzinga via Alpaca, offre gratuite).

    Alpaca renvoie les plus récentes d'abord : si on atteint `maximum`, ce sont les plus anciennes qui sautent.
    """
    return _news.get_news(NewsRequest(start=depuis, limit=maximum)).data.get("news", [])


def news_entre(debut: datetime, fin: datetime, maximum: int) -> list:
    """Les news publiées entre deux dates : sert à réparer des fiches mal stockées."""
    return _news.get_news(NewsRequest(start=debut, end=fin, limit=maximum)).data.get("news", [])
