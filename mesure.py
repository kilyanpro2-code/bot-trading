"""Mesure : compare les notes des règles avec TES étiquettes, la vérité de terrain.

C'est la même logique que pour évaluer un antivirus ou un IDS en cyber :
- vrai positif : les règles alertent, et c'était vraiment important ;
- faux positif : les règles alertent pour rien (fausse alerte) ;
- faux négatif : les règles ne disent rien alors que c'était important (raté) ;
- vrai négatif : pas d'alerte, et rien d'important.

Règles de la mesure :
- On n'étiquette que des news FRAÎCHES (7 jours au plus) : sur une news plus vieille, tu sais déjà si le
  marché a bougé, et ça fausserait ton jugement.
- Les ratés se mesurent sur le tirage « aleatoire » : tiré au hasard parmi toutes les news fraîches, quelle
  que soit leur note. Ces étiquettes ne dépendent d'aucune règle : elles restent valables quand les règles changent.
- La précision se mesure sur les alertes publiées DEPUIS la mise en place des règles actuelles. On les
  étiquette toutes, tant qu'elles sont fraîches, en commençant par les plus proches de l'expiration.
  La couverture (combien sont étiquetées) est toujours affichée.
- Une étiquette répond à la question avec la liste des géants du jour où elle a été donnée. Si un géant
  entre ou sort de la liste, les étiquettes des news qui le concernent sont « à revoir » : écartées de la
  mesure, et reproposées à l'aveugle tant que la news est fraîche.
"""
import math
from dataclasses import dataclass
from datetime import timedelta

from veilleur import SEUIL  # noqa: F401  (le seuil est une règle : il vit dans veilleur.py)

# La question posée pour chaque étiquette. Fixe, mot pour mot, pour que tes réponses ne dérivent pas
# d'un mois à l'autre. Le README doit la contenir à l'identique (test pytest).
DEFINITION_O = ("Cette news peut-elle faire bouger TOUT le marché américain, "
                "ou l'un des géants du S&P 500 ?")

# Pas de « passer » : les news qu'on passerait seraient les ambiguës, justement celles où règles et vérité
# divergent. Dans le doute, on répond n, donc « o » veut dire « clairement important ».
REGLE_DU_DOUTE = "Dans le doute, réponds n : « o » veut dire « clairement important »."

FRAICHEUR = timedelta(days=7)   # au-delà, une news n'est plus proposée à l'étiquetage
IMPORTANTES_MIN = 30            # « o » tirés au hasard pour un premier ordre de grandeur des ratés

# Liste des géants affichée par le guide avant la v8.1 (étiquettes sans liste enregistrée).
GEANTS_AVANT_V81 = frozenset({"NVDA", "AAPL", "MSFT", "GOOGL", "GOOG", "AMZN", "AVGO", "META", "MU",
                              "TSLA", "JPM"})


def wilson(succes: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    """Fourchette à 95 % d'une proportion (méthode de Wilson), valable pour un tirage au hasard."""
    if total == 0:
        return None
    p = succes / total
    denominateur = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominateur
    marge = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominateur
    return max(0.0, centre - marge), min(1.0, centre + marge)


def liste_en_texte(codes) -> str:
    return ",".join(sorted(codes))


def a_revoir(symboles: str, geants_etiquette: str | None, geants_actuels) -> bool:
    """Vrai si la news concerne un géant entré ou sorti de la liste depuis l'étiquette."""
    avant = frozenset(geants_etiquette.split(",")) if geants_etiquette else GEANTS_AVANT_V81
    changes = avant ^ frozenset(geants_actuels)
    return bool(changes & frozenset(symboles.split(",") if symboles else ()))


@dataclass(frozen=True)
class Mesure:
    alertes_population: int  # alertes publiées depuis la mise en place des règles actuelles
    alertes_justes: int      # parmi elles, étiquetées et importantes pour toi
    fausses_alertes: int     # parmi elles, étiquetées et sans importance pour toi
    tirees: int              # news tirées au hasard et étiquetées
    importantes_tirees: int  # parmi elles, celles que tu juges importantes
    ratees_tirees: int       # parmi ces importantes, celles que les règles n'ont PAS signalées

    @property
    def alertes(self) -> int:
        return self.alertes_justes + self.fausses_alertes

    @property
    def precision(self) -> float | None:
        return self.alertes_justes / self.alertes if self.alertes else None

    @property
    def taux_de_rates(self) -> float | None:
        return self.ratees_tirees / self.importantes_tirees if self.importantes_tirees else None

    @property
    def part_importantes(self) -> float | None:
        return self.importantes_tirees / self.tirees if self.tirees else None


def mesurer(etiquettes, alertes_population: int) -> Mesure:
    """etiquettes : (note actuelle, ton étiquette True = importante, tirage, publiée depuis les règles actuelles).

    Les étiquettes « à revoir » doivent déjà avoir été retirées.
    """
    signalees = [importante for note, importante, _, recente in etiquettes if note >= SEUIL and recente]
    aleatoires = [(note, importante) for note, importante, tirage, _ in etiquettes if tirage == "aleatoire"]
    return Mesure(
        alertes_population=alertes_population,
        alertes_justes=sum(1 for importante in signalees if importante),
        fausses_alertes=sum(1 for importante in signalees if not importante),
        tirees=len(aleatoires),
        importantes_tirees=sum(1 for _, importante in aleatoires if importante),
        ratees_tirees=sum(1 for note, importante in aleatoires if importante and note < SEUIL),
    )
