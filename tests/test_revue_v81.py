"""Deux défauts trouvés à la revue de la v8.1 : ces tests échouent sur la v8.1 et passent une fois corrigés."""
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("ALPACA_API_KEY", "test")
os.environ.setdefault("ALPACA_SECRET_KEY", "test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import journal  # noqa: E402
import main  # noqa: E402
import mesure  # noqa: E402
import veilleur  # noqa: E402
from veilleur import Fiche  # noqa: E402


def test_nettoyer_ne_colle_pas_les_mots():
    # Saut de ligne, tabulation ou espace insécable entre deux mots : ils doivent rester séparés.
    assert veilleur.nettoyer("Fed\nRaises Rates") == "Fed Raises Rates"
    assert veilleur.nettoyer("S&P\xa0500 Hits Record") == "S&P 500 Hits Record"
    assert veilleur.nettoyer("Powell\tSays") == "Powell Says"
    # Les caractères invisibles et de contrôle, eux, disparaissent toujours.
    assert veilleur.nettoyer("Nvi\u200bdia") == "Nvidia"
    assert veilleur.nettoyer("\x1b[31mRouge") == "[31mRouge"
    # Conséquence directe sur la note : une news macro étiquetée SPY doit rester en note 5.
    assert veilleur.classer(veilleur.nettoyer("Fed\nRaises Rates"), "", ["SPY"])[0] == 5


def test_seance_interrompue_garde_un_tirage_uniforme(tmp_path, monkeypatch):
    """2000 news fraîches, dont 5 % d'alertes toutes déjà étiquetées. 40 séances, chacune arrêtée avec « q »
    après 5 réponses. Le tirage aléatoire doit contenir environ 5 % d'alertes : sinon le taux de ratés est faux.
    Sur la v8.1, les news déjà étiquetées sont marquées dès la composition de la séance : on obtient ~15 %."""
    random.seed(1)
    monkeypatch.setattr(journal, "CHEMIN", tmp_path / "journal.db")
    maintenant = datetime.now(timezone.utc)
    journal.debut_des_regles(veilleur.VERSION_REGLES)
    fiches = []
    for i in range(2000):
        alerte = i < 100
        publiee = (maintenant - timedelta(minutes=random.randint(1, 3 * 24 * 60))).isoformat(timespec="seconds")
        fiches.append(Fiche(i + 1, publiee, f"news {i}", "test", "AAPL" if alerte else "XYZ",
                            4 if alerte else 1, "test", "neutre", "", ""))
    journal.enregistrer_fiches(fiches)
    liste = mesure.liste_en_texte(veilleur.CODES_GEANTS)
    for id_news in range(1, 101):
        journal.enregistrer_etiquette(id_news, True, "alerte", liste)

    for _ in range(40):
        reponses = iter(["n"] * 5 + ["q"])
        monkeypatch.setattr("builtins.input", lambda _invite: next(reponses))
        main.etiqueter()

    notes = [note for (_, _, tirage, _, note, *_reste) in journal.etiquettes_detaillees() if tirage == "aleatoire"]
    part_alertes = sum(1 for note in notes if note >= veilleur.SEUIL) / len(notes)
    assert part_alertes < 0.10, f"{part_alertes:.0%} d'alertes dans le tirage aléatoire, pour 5 % en vrai"
