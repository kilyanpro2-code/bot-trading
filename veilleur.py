"""Veilleur : lit les news du marché et les classe avec des règles (sans IA).

Aucune IA ici : chaque note vient des listes de mots-clés ci-dessous, que tu peux
lire et modifier toi-même. Le veilleur OBSERVE seulement : il ne propose ni ne passe
aucun ordre. Toutes les fonctions sont pures (pas de réseau), donc testables avec pytest.
"""
import ast
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

# --- Règles modifiables (les news Benzinga sont en anglais) ---------------------------
# Note 5 : macro-économie, ce qui fait bouger tout le marché
MOTS_MACRO = ("fed", "federal reserve", "fomc", "powell", "interest rate", "rate cut", "rate hike",
              "cpi", "inflation", "jobs report", "payroll", "unemployment", "gdp", "recession", "tariff")
# Note 4 : événements d'entreprise importants
MOTS_ENTREPRISE = ("earnings", "guidance", "downgrade", "upgrade", "sec", "lawsuit", "bankruptcy",
                   "merger", "acquisition", "layoff", "buyback")
# Note 3 : le marché dans son ensemble
MOTS_MARCHE = ("s&p 500", "spy", "nasdaq", "dow jones", "treasury", "yield", "oil", "vix", "volatility")

# --- Pour qui la news compte-t-elle ? (d'après les codes boursiers collés par Benzinga) ---
# Constaté sur tes vraies données le 25/09/2026 : les news macro et politiques sont étiquetées
# "SPY", les news obligataires "TLT" ou "IEF".
CODES_MARCHE = frozenset({"SPY", "VOO", "IVV", "QQQ", "DIA", "IWM", "TLT", "IEF", "SHY"})
# Les géants du S&P 500 : UNE seule liste, dans ce fichier, pour que la modifier change l'empreinte des
# règles (donc reclasse l'archive). Le guide de --etiqueter, le README et les tests la reprennent d'ici.
# Règle d'entrée et de sortie, avec hystérésis pour qu'un titre qui oscille ne change pas la liste chaque mois :
# un nom ENTRE au-dessus de 1,3 % du S&P 500 et SORT sous 1,1 %.
# Source : dépôt officiel de SPY auprès de la SEC du 30/06/2026, poids recalculés au 25/09/2026.
# La date de vérification n'est PAS ici (sinon chaque vérification changerait l'empreinte) :
# c'est un événement du journal, écrit par  python main.py --geants-verifies.
# Pour chaque code : le nom affiché, puis les noms sous lesquels il apparaît dans un titre. Une news ne compte
# comme « géant » que si le titre le nomme : sinon c'est un article qui le cite en passant.
GEANTS = {
    "NVDA": ("Nvidia", ("nvidia", "nvda")),
    "AAPL": ("Apple", ("apple", "aapl")),
    "MSFT": ("Microsoft", ("microsoft", "msft")),
    "GOOGL": ("Alphabet", ("alphabet", "google", "googl")),
    "GOOG": ("Alphabet", ("alphabet", "google", "goog")),
    "AMZN": ("Amazon", ("amazon", "amzn")),
    "AVGO": ("Broadcom", ("broadcom", "avgo")),
    "META": ("Meta", ("meta",)),
    "MU": ("Micron", ("micron",)),
    "TSLA": ("Tesla", ("tesla", "tsla")),
    "AMD": ("AMD", ("amd", "advanced micro devices")),
    "BRK.B": ("Berkshire", ("berkshire",)),
    "BRK-B": ("Berkshire", ("berkshire",)),
    "LLY": ("Eli Lilly", ("eli lilly", "lilly")),
    "JPM": ("JPMorgan", ("jpmorgan", "jp morgan", "jpm")),
}
NOMS_GEANTS = {code: noms for code, (_, noms) in GEANTS.items()}
CODES_GEANTS = frozenset(GEANTS)
NOMS_AFFICHES = tuple(dict.fromkeys(nom for nom, _ in GEANTS.values()))   # sans doublon, dans l'ordre

# Seuil d'alerte : une news est « signalée » si sa note atteint ce seuil. Il définit ce qu'est une alerte,
# c'est donc une règle : il vit ici pour que le changer change l'empreinte.
SEUIL = 4

MOTS_POSITIFS = ("beat", "surge", "soar", "rally", "rallies", "rallied", "record high", "raises guidance",
                 "upgrade", "rate cut", "jump", "gain")
MOTS_NEGATIFS = ("record low", "miss", "plunge", "tumble", "sell-off", "selloff", "cuts guidance", "downgrade",
                 "recession", "layoff", "lawsuit", "bankruptcy", "rate hike", "slump", "fall", "drop",
                 "dropped")


def empreinte(code: str) -> str:
    """Empreinte d'un code Python, calculée sur son arbre syntaxique.

    Commentaires, lignes vides, mise en forme et fins de ligne n'existent pas dans l'arbre, et on en retire
    les docstrings : seul un vrai changement de code change l'empreinte. Une nouvelle version de Python peut
    aussi la changer (rare, et dans le bon sens d'erreur).
    """
    arbre = ast.parse(code)
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and noeud.body:
            premier = noeud.body[0]
            if (isinstance(premier, ast.Expr) and isinstance(premier.value, ast.Constant)
                    and isinstance(premier.value.value, str)):
                noeud.body = noeud.body[1:] or [ast.Pass()]
    return hashlib.sha256(ast.dump(arbre).encode("utf-8")).hexdigest()[:8]


# Version des règles : l'empreinte du code de CE fichier. Tu changes un mot-clé, un géant, le seuil ou la
# logique de notation, la version change toute seule et toute l'archive est reclassée.
VERSION_REGLES = empreinte(Path(__file__).read_text(encoding="utf-8-sig"))

# --- Combien de news lire -------------------------------------------------------------
MAX_NEWS = 2000               # Alpaca publie 600 à 900 news par jour en semaine
FENETRE_MIN = timedelta(hours=24)
FENETRE_MAX = timedelta(days=4)   # couvre un week-end prolongé


def fenetre_de_lecture(maintenant: datetime, derniere_veille: datetime | None) -> datetime:
    """Date à partir de laquelle lire les news.

    On remonte jusqu'à la dernière veille (5 min de chevauchement, les doublons sont ignorés),
    pour ne rien rater entre deux passages, même après un week-end. Au minimum 24h, au maximum 4 jours.
    """
    depuis = maintenant - FENETRE_MIN
    if derniere_veille is not None:
        depuis = min(depuis, derniere_veille - timedelta(minutes=5))
    return max(depuis, maintenant - FENETRE_MAX)


def trou_non_lu(maintenant: datetime, derniere_veille: datetime | None) -> timedelta | None:
    """Durée des news qui ne seront PAS lues parce que la dernière veille date de plus de 4 jours."""
    if derniere_veille is None:
        return None
    trou = (maintenant - FENETRE_MAX) - (derniere_veille - timedelta(minutes=5))
    return trou if trou > timedelta(0) else None


@dataclass(frozen=True)
class Fiche:
    id_news: int
    publiee_le: str
    titre: str
    source: str
    symboles: str
    note: int          # importance de 1 à 5
    theme: str
    sentiment: str
    mots: str          # les mots-clés qui ont déclenché la note : on sait toujours POURQUOI
    url: str
    resume: str = ""   # gardé pour pouvoir reclasser plus tard (ou comparer avec une IA)
    regles: str = VERSION_REGLES


def nettoyer(texte: str | None, longueur_max: int = 300) -> str:
    """Les news sont des entrées NON FIABLES : on retire les caractères de contrôle.

    Un titre piégé pourrait contenir des séquences invisibles qui manipulent ton terminal.
    """
    # Un blanc invisible (saut de ligne, tabulation, espace insécable) devient une espace : sinon il collerait
    # deux mots (« Fed\nRaises » donnerait « FedRaises »). Les autres caractères de contrôle disparaissent.
    propre = "".join(c if c.isprintable() else (" " if c.isspace() else "") for c in (texte or ""))
    return " ".join(propre.split())[:longueur_max]


def trouver(mots: tuple[str, ...], texte: str) -> list[str]:
    """Les mots de la liste présents dans le texte (pluriels, -ed et -ing acceptés).

    Le \\b impose un mot entier : "fed" ne se déclenche pas sur "FedEx",
    et "miss" ne se déclenche pas sur "mission".
    """
    return [m for m in mots if re.search(rf"\b{re.escape(m)}(?:s|es|ed|d|ing)?\b", texte)]


def perimetre(symboles, titre_min: str = "") -> str:
    """Pour qui la news compte : tout le marché, un géant du S&P 500, une autre entreprise, ou personne."""
    codes = set(symboles)
    if codes & CODES_MARCHE:
        return "marché"
    geants = codes & CODES_GEANTS
    if any(trouver(NOMS_GEANTS[code], titre_min) for code in geants):
        return "géant"
    if codes:
        return "autre"
    return "sans code"


def classer(titre: str, resume: str = "", symboles=()) -> tuple[int, str, str, list[str]]:
    """Renvoie (note d'importance de 1 à 5, thème, sentiment, mots trouvés).

    La note dépend d'abord de QUI est concerné (les codes boursiers), puis des mots.
    Un mot macro compte beaucoup plus dans le titre que perdu dans le résumé.
    """
    titre_min = titre.lower()
    texte = f"{titre} {resume}".lower()
    macro_titre = trouver(MOTS_MACRO, titre_min)
    marche_titre = trouver(MOTS_MARCHE, titre_min)
    macro = trouver(MOTS_MACRO, texte)
    marche = trouver(MOTS_MARCHE, texte)
    entreprise = trouver(MOTS_ENTREPRISE, texte)
    zone = perimetre(symboles, titre_min)

    if zone == "marché":
        if macro_titre:
            note, theme = 5, "macro"
        elif macro or marche:
            note, theme = 3, "marché"
        else:
            note, theme = 2, "général"
    elif zone == "géant":
        note, theme = (4 if entreprise else 3), "géant"
    elif zone == "sans code":
        if macro_titre:
            note, theme = 3, "macro"
        elif marche_titre:
            note, theme = 2, "marché"
        else:
            note, theme = 1, "divers"
    else:  # une entreprise hors des géants : pèse trop peu dans SPY
        note, theme = 1, "autre"

    positifs, negatifs = trouver(MOTS_POSITIFS, texte), trouver(MOTS_NEGATIFS, texte)
    if len(positifs) > len(negatifs):
        sentiment = "positif"
    elif len(negatifs) > len(positifs):
        sentiment = "négatif"
    else:
        sentiment = "neutre"

    return note, theme, sentiment, sorted(set(macro + entreprise + marche + positifs + negatifs))


def codes_depuis_texte(symboles: str) -> list[str]:
    return symboles.split(",") if symboles else []


def reclasser(titre: str, resume: str, symboles: str) -> tuple[int, str, str, str]:
    """Rejoue les règles actuelles sur une fiche stockée (titre, résumé et codes tels qu'archivés)."""
    note, theme, sentiment, mots = classer(titre, resume, codes_depuis_texte(symboles))
    return note, theme, sentiment, ", ".join(mots)


def fiches_depuis(news: list) -> list[Fiche]:
    """Transforme les news brutes en fiches, les plus importantes en premier.

    On classe EXACTEMENT ce qu'on stocke (titre, résumé et codes nettoyés) : rejouer les règles
    sur l'archive redonne donc toujours les mêmes notes. Un test pytest le vérifie.
    """
    fiches = []
    for n in news:
        titre = nettoyer(n.headline)
        resume = nettoyer(n.summary, 1000)
        symboles = nettoyer(",".join(n.symbols or []), 2000)
        note, theme, sentiment, mots = classer(titre, resume, codes_depuis_texte(symboles))
        fiches.append(Fiche(
            id_news=int(n.id),
            publiee_le=n.created_at.isoformat(timespec="seconds"),
            titre=titre,
            source=nettoyer(n.source, 40),
            symboles=symboles,
            note=note,
            theme=theme,
            sentiment=sentiment,
            mots=", ".join(mots),
            url=nettoyer(n.url, 500),
            resume=resume,
        ))
    return sorted(fiches, key=lambda f: (f.note, f.publiee_le), reverse=True)
