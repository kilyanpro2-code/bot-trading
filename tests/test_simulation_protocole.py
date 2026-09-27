"""Simulation du PROTOCOLE.md (validation du juge IA) avec des juges fictifs de qualité connue.

Chaque news a une « vraie » réponse humaine (sa première étiquette). Le juge et les règles se trompent avec des
taux fixés, et on applique le protocole à la lettre : strates, tirage unique, poids recalculés sur les news
étiquetées, quatre minimums, une seule évaluation.

Deux variantes du protocole :
- « v3 »       : le texte de la v3 (pas de plancher sur R_o ; une panne partielle rend les news « rejetées ») ;
- « corrigee » : plancher R_o >= 80 % et erreurs d'infrastructure relancées au lieu d'être « rejetées ».

Utilisation :
- tableau complet (1000 validations par scénario, les deux variantes) : python test_simulation_protocole.py
- test pytest (300 validations par scénario, variante corrigée seulement) : python -m pytest test_simulation_protocole.py
Dépendance : numpy (pip install numpy).

Quand le protocole sera codé dans le bot, une_validation() devra appeler les vraies fonctions (strates, poids,
décision) au lieu de les recopier : sinon le test vérifie une copie, pas le code qui décidera.
"""
import numpy as np

NEWS_PAR_JOUR = 690
PART_IMPORTANTES = 0.03
TIRAGE = {"o": 0.40, "rejetee": 1.0, "n_regles": 1.0, "n_autres": 0.05}
EXPIRATION = 0.05                 # part des news tirées qui expirent sans étiquette
DELAI_REGULARITE = 6              # jours avant qu'une seconde réponse soit disponible
MINIMUMS = {"o_humains": 60, "o_juge": 60, "o_reproposes": 60, "n_autres": 1000}
PLANCHER_RO = 0.80


def une_validation(rng, rappel_juge, precision_juge, regularite_o, variante, jours_de_panne=()):
    # Taux de fausses alertes du juge qui donne la précision voulue.
    fp_juge = PART_IMPORTANTES * rappel_juge * (1 / precision_juge - 1) / (1 - PART_IMPORTANTES)
    N = {s: 0 for s in TIRAGE}            # effectif de chaque strate (toutes les news jugées)
    n = {s: 0 for s in TIRAGE}            # news étiquetées dans chaque strate
    o_et_juge_o = {s: 0 for s in TIRAGE}  # « o » humains jugés « o » par le juge
    o_humains = {s: 0 for s in TIRAGE}    # « o » humains
    reproposes, confirmes = [], []        # par jour de disponibilité
    for jour in range(365):
        h = rng.random(NEWS_PAR_JOUR) < PART_IMPORTANTES                       # première réponse humaine
        alerte_regles = rng.random(NEWS_PAR_JOUR) < np.where(h, 0.5, 0.008)
        rejet = rng.random(NEWS_PAR_JOUR) < np.where(h, 0.02, 0.001)           # refus, plus fréquents sur les « o »
        if variante == "v3" and jour in jours_de_panne:
            rejet |= rng.random(NEWS_PAR_JOUR) < 0.5                           # panne partielle : 50 % des requêtes
        juge_o = ~rejet & (rng.random(NEWS_PAR_JOUR) < np.where(h, rappel_juge, fp_juge))
        strate = np.where(rejet, "rejetee", np.where(juge_o, "o", np.where(alerte_regles, "n_regles", "n_autres")))
        for s, p in TIRAGE.items():
            dans_s = strate == s
            N[s] += dans_s.sum()
            etiquetee = dans_s & (rng.random(NEWS_PAR_JOUR) < p) & (rng.random(NEWS_PAR_JOUR) >= EXPIRATION)
            n[s] += etiquetee.sum()
            o_humains[s] += (etiquetee & h).sum()
            o_et_juge_o[s] += (etiquetee & h & juge_o).sum()
            nb_o = (etiquetee & h).sum()
            nb_repro = rng.binomial(nb_o, 0.5)
            reproposes.append((jour + DELAI_REGULARITE, nb_repro, rng.binomial(nb_repro, regularite_o)))
        dispo = [(r, c) for j, r, c in reproposes if j <= jour]
        nb_repro, nb_conf = sum(r for r, _ in dispo), sum(c for _, c in dispo)
        compteurs = {"o_humains": sum(o_humains.values()), "o_juge": n["o"],
                     "o_reproposes": nb_repro, "n_autres": n["n_autres"]}
        if all(compteurs[k] >= MINIMUMS[k] for k in MINIMUMS):              # une seule évaluation
            r_o = nb_conf / nb_repro
            if variante == "corrigee" and r_o < PLANCHER_RO:
                return "arrêt : R_o sous le plancher", jour + 1, None
            poids = {s: N[s] / n[s] for s in TIRAGE if n[s]}
            a = sum(poids[s] * o_et_juge_o[s] for s in poids) / sum(poids[s] * o_humains[s] for s in poids)
            b = o_humains["o"] / n["o"]
            valide = a >= r_o - 0.10 and b >= r_o - 0.10
            return ("validé" if valide else "échec"), jour + 1, a
    return "jamais évalué", 365, None


SCENARIOS = [
    ("Juge bon (rappel 90 %, précision 90 %), humain régulier à 90 %", dict(rappel_juge=0.90, precision_juge=0.90, regularite_o=0.90)),
    ("Juge mauvais (rappel 60 %), humain régulier à 90 %", dict(rappel_juge=0.60, precision_juge=0.90, regularite_o=0.90)),
    ("Juge mauvais (rappel 60 %), humain irrégulier (R_o 65 %)", dict(rappel_juge=0.60, precision_juge=0.90, regularite_o=0.65)),
    ("Juge bon, 3 jours de panne partielle (50 % des requêtes)", dict(rappel_juge=0.90, precision_juge=0.90, regularite_o=0.90, jours_de_panne=(3, 10, 17))),
]

def repeter(params, variante, repetitions, graine=2026):
    """Rejoue une validation `repetitions` fois : parts de chaque issue, jour médian, rappel mesuré moyen."""
    rng = np.random.default_rng(graine)
    issues, jours, rappels = {}, [], []
    for _ in range(repetitions):
        issue, jour, a = une_validation(rng, variante=variante, **params)
        issues[issue] = issues.get(issue, 0) + 1
        jours.append(jour)
        if a is not None:
            rappels.append(a)
    parts = {k: v / repetitions for k, v in issues.items()}
    return parts, float(np.median(jours)), (float(np.mean(rappels)) if rappels else None)


def test_protocole_corrige():
    """Les quatre scénarios doivent donner le résultat attendu avec le protocole corrigé."""
    bon, mauvais, irregulier, panne = (params for _, params in SCENARIOS)
    parts, _, _ = repeter(bon, "corrigee", 300)
    assert parts.get("validé", 0) >= 0.90, parts
    parts, _, _ = repeter(mauvais, "corrigee", 300)
    assert parts.get("échec", 0) >= 0.97, parts
    parts, _, _ = repeter(irregulier, "corrigee", 300)
    assert parts.get("arrêt : R_o sous le plancher", 0) >= 0.97, parts
    parts, _, _ = repeter(panne, "corrigee", 300)
    assert parts.get("échec", 0) <= 0.08, parts


if __name__ == "__main__":
    for titre, params in SCENARIOS:
        print(titre)
        for variante in ("v3", "corrigee"):
            parts, jour, rappel = repeter(params, variante, 1000)
            detail = ", ".join(f"{k} {v:.1%}" for k, v in sorted(parts.items()))
            suite = f", rappel mesuré moyen {rappel:.0%}" if rappel is not None else ""
            print(f"  {variante:9} : {detail} | évaluation au jour {jour:.0f} (médiane){suite}")
