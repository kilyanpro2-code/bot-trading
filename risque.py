"""Risk manager : règles codées en dur, fonctions pures (aucun accès réseau).

Aucune IA, aucun fichier .env et aucun autre module ne peut modifier ces limites.
Pour en changer une, on édite ce fichier à la main, on met le README à jour, et on relance `pytest`.

Tous les montants sont en Decimal, jamais en float : en float, 0.1 + 0.2 donne 0.30000000000000004,
et un cas « pile à la limite » pourrait tomber d'un côté ou de l'autre.
"""
from dataclasses import dataclass
from decimal import Decimal

# --- Limites en dur ----------------------------------------------------------
SYMBOLES_AUTORISES = frozenset({"SPY", "QQQ"})  # liste blanche
PART_MAX_PAR_LIGNE = Decimal("0.05")    # 5 % du capital max sur une même ligne
MONTANT_MAX_ORDRE = Decimal("10000")    # plafond absolu par ordre, en dollars
NB_POSITIONS_MAX = 5
NB_ORDRES_MAX_JOUR = 10
PERTE_MAX_JOUR = Decimal("0.02")        # une perte du jour qui ATTEINT 2 % déclenche le coupe-circuit


@dataclass(frozen=True)
class Proposition:
    symbole: str
    sens: str          # "achat" ou "vente"
    montant: Decimal   # en dollars
    raison: str


@dataclass(frozen=True)
class EtatCompte:
    capital: Decimal
    capital_veille: Decimal
    positions: dict[str, Decimal]   # symbole -> valeur de marché en dollars
    marche_ouvert: bool
    ordres_du_jour: int


def en_decimal(valeur) -> Decimal:
    """Convertit sans passer par float (un float mal arrondi resterait mal arrondi)."""
    return valeur if isinstance(valeur, Decimal) else Decimal(str(valeur))


def donnees_valides(etat: EtatCompte) -> tuple[bool, str]:
    """Vérifie les chiffres lus chez le courtier AVANT toute décision.

    Une valeur non finie (NaN, infini), nulle ou négative bloque tous les ordres de la réunion.
    On ne liquide JAMAIS sur la foi d'une donnée fausse : c'est à un humain de regarder.
    Attention : en Decimal, comparer un NaN lève une exception, d'où is_finite() en premier.
    """
    for nom, valeur in (("capital", etat.capital), ("capital de la veille", etat.capital_veille)):
        valeur = en_decimal(valeur)
        if not valeur.is_finite() or valeur <= 0:
            return False, f"{nom} invalide : {valeur}"
    for symbole, valeur in etat.positions.items():
        valeur = en_decimal(valeur)
        if not valeur.is_finite() or valeur < 0:
            return False, f"position {symbole} invalide : {valeur}"
    return True, "OK"


def verifier_coupe_circuit(etat: EtatCompte) -> tuple[bool, str]:
    """Renvoie (True, motif) si la perte du jour atteint la limite. Les données doivent être valides."""
    if not donnees_valides(etat)[0]:
        return False, "données invalides : pas de décision"
    perte = (en_decimal(etat.capital_veille) - en_decimal(etat.capital)) / en_decimal(etat.capital_veille)
    if perte >= PERTE_MAX_JOUR:
        return True, f"Perte du jour {perte:.2%} (limite {PERTE_MAX_JOUR:.0%})"
    return False, ""


def valider(p: Proposition, etat: EtatCompte) -> tuple[bool, str]:
    """Contrôle une proposition d'ordre. Renvoie (acceptée, motif)."""
    valides, motif = donnees_valides(etat)
    if not valides:
        return False, f"Données invalides ({motif})"
    if p.symbole not in SYMBOLES_AUTORISES:
        return False, f"{p.symbole} hors liste blanche"
    if p.sens not in ("achat", "vente"):
        return False, f"Sens inconnu : {p.sens!r}"
    if not etat.marche_ouvert:
        return False, "Marché fermé"
    if etat.ordres_du_jour >= NB_ORDRES_MAX_JOUR:
        return False, "Quota d'ordres du jour atteint"

    if p.sens == "vente":
        if p.symbole not in etat.positions:
            return False, "Vente à découvert interdite"
        return True, "OK"

    # Achat. is_finite() d'abord : en Decimal, comparer un NaN lève une exception.
    montant = en_decimal(p.montant)
    if not montant.is_finite() or montant <= 0 or montant > MONTANT_MAX_ORDRE:
        return False, f"Montant invalide : {montant}"
    deja_investi = en_decimal(etat.positions.get(p.symbole, Decimal("0")))
    if deja_investi + montant > PART_MAX_PAR_LIGNE * en_decimal(etat.capital):
        return False, f"Dépasserait {PART_MAX_PAR_LIGNE:.0%} du capital sur {p.symbole}"
    if p.symbole not in etat.positions and len(etat.positions) >= NB_POSITIONS_MAX:
        return False, f"Déjà {NB_POSITIONS_MAX} positions ouvertes"
    return True, "OK"
