"""Journal SQLite : chaque événement, proposition d'ordre et fiche de veille est tracé."""
import random
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from config import RACINE
from veilleur import SEUIL

CHEMIN = RACINE / "journal.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS evenements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    horodatage TEXT NOT NULL,
    niveau TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ordres (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    horodatage TEXT NOT NULL,
    symbole TEXT NOT NULL,
    sens TEXT NOT NULL,
    montant REAL,
    raison TEXT,
    accepte INTEGER NOT NULL,
    motif_risque TEXT,
    id_courtier TEXT
);
CREATE TABLE IF NOT EXISTS fiches (
    id_news INTEGER PRIMARY KEY,
    publiee_le TEXT,
    titre TEXT,
    source TEXT,
    symboles TEXT,
    note INTEGER,
    theme TEXT,
    sentiment TEXT,
    mots TEXT,
    url TEXT,
    lue_le TEXT NOT NULL,
    resume TEXT,
    regles TEXT
);
CREATE TABLE IF NOT EXISTS etiquettes (
    id_news INTEGER PRIMARY KEY,
    importante INTEGER NOT NULL,
    etiquete_le TEXT NOT NULL,
    tirage TEXT,
    geants TEXT
);
CREATE TABLE IF NOT EXISTS versions (
    regles TEXT PRIMARY KEY,
    depuis TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS migrations (
    nom TEXT PRIMARY KEY,
    faite_le TEXT NOT NULL
);
"""

# Colonnes ajoutées après coup : une base créée par une ancienne version ne les a pas encore.
_COLONNES_AJOUTEES = {"fiches": ("resume", "regles"), "etiquettes": ("tirage", "geants")}
_NOMS_AUTORISES = frozenset({"fiches", "etiquettes", "resume", "regles", "tirage", "geants"})


def _nom_sql(nom: str) -> str:
    """Seuls des noms écrits dans ce fichier peuvent entrer dans une f-string SQL."""
    if nom not in _NOMS_AUTORISES:
        raise ValueError(f"nom SQL non autorisé : {nom!r}")
    return nom


def _migrations_uniques(con) -> None:
    """Corrections de données à faire une seule fois (chacune est notée dans la table migrations)."""
    faites = {nom for (nom,) in con.execute("SELECT nom FROM migrations")}
    if "aleatoire_v8" not in faites:
        # Les étiquettes « aleatoire » de la v8 (sans liste des géants) ont été tirées dans toute l'archive,
        # sans limite de 7 jours et avec le défaut de tirage corrigé depuis : on les sort du calcul des ratés.
        con.execute("UPDATE etiquettes SET tirage = 'aleatoire_v8' WHERE tirage = 'aleatoire' AND geants IS NULL")
        con.execute("INSERT INTO migrations (nom, faite_le) VALUES ('aleatoire_v8', ?)", (_maintenant(),))


@contextmanager
def _base():
    con = sqlite3.connect(CHEMIN)
    try:
        con.executescript(_SCHEMA)
        # Seule exception à la règle « pas de f-string dans le SQL » : SQLite n'accepte pas de « ? »
        # pour un NOM de table ou de colonne. Ces noms viennent de notre code, jamais de l'extérieur.
        for table, colonnes in _COLONNES_AJOUTEES.items():
            existantes = {ligne[1] for ligne in con.execute(f"PRAGMA table_info({_nom_sql(table)})")}
            for colonne in colonnes:
                if colonne not in existantes:
                    con.execute(f"ALTER TABLE {_nom_sql(table)} ADD COLUMN {_nom_sql(colonne)} TEXT")
        _migrations_uniques(con)
        yield con
        con.commit()
    finally:
        con.close()


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# Toutes les requêtes sont paramétrées (les "?") : jamais de f-string dans du SQL,
# donc pas d'injection SQL possible, même quand des agents IA écriront ici.

def noter(niveau: str, message: str) -> None:
    with _base() as con:
        con.execute("INSERT INTO evenements (horodatage, niveau, message) VALUES (?, ?, ?)",
                    (_maintenant(), niveau, message))
    print(f"[{niveau}] {message}")


def enregistrer_ordre(p, accepte: bool, motif: str, id_courtier: str | None) -> None:
    with _base() as con:
        con.execute(
            "INSERT INTO ordres (horodatage, symbole, sens, montant, raison, accepte, "
            "motif_risque, id_courtier) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (_maintenant(), p.symbole, p.sens, float(p.montant), p.raison, int(accepte), motif, id_courtier),
        )


def enregistrer_fiches(fiches) -> int:
    """Archive les fiches du veilleur. Une news déjà vue est ignorée. Renvoie le nombre de nouvelles."""
    with _base() as con:
        avant = con.total_changes
        con.executemany(
            "INSERT OR IGNORE INTO fiches (id_news, publiee_le, titre, source, symboles, note, theme, "
            "sentiment, mots, url, lue_le, resume, regles) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(f.id_news, f.publiee_le, f.titre, f.source, f.symboles, f.note, f.theme,
              f.sentiment, f.mots, f.url, _maintenant(), f.resume, f.regles) for f in fiches],
        )
        nouvelles = con.total_changes - avant
        # Une news relue est mise à jour en entier (texte, codes ET classement) : si Benzinga l'a modifiée,
        # ou si les règles ont changé, ce qui est stocké reste exactement ce qui a été noté.
        con.executemany(
            "UPDATE fiches SET publiee_le = ?, titre = ?, source = ?, symboles = ?, note = ?, theme = ?, "
            "sentiment = ?, mots = ?, url = ?, resume = ?, regles = ? WHERE id_news = ?",
            [(f.publiee_le, f.titre, f.source, f.symboles, f.note, f.theme, f.sentiment, f.mots, f.url,
              f.resume, f.regles, f.id_news) for f in fiches],
        )
        return nouvelles


def fiches_importantes(regles: str, note_min: int = SEUIL, n: int = 20) -> list[tuple[int, str, str]]:
    """Les fiches classées par la version `regles`, les plus importantes et récentes d'abord."""
    with _base() as con:
        return con.execute(
            "SELECT note, symboles, titre FROM fiches WHERE regles = ? AND note >= ? "
            "ORDER BY note DESC, publiee_le DESC LIMIT ?", (regles, note_min, n),
        ).fetchall()


def derniere_veille() -> datetime | None:
    """Date du dernier passage du veilleur, ou None s'il n'est jamais passé."""
    with _base() as con:
        (valeur,) = con.execute("SELECT MAX(horodatage) FROM evenements WHERE niveau = 'VEILLE'").fetchone()
    return datetime.fromisoformat(valeur) if valeur else None


def ordres_envoyes_aujourdhui() -> int:
    debut_du_jour = datetime.now(timezone.utc).date().isoformat()
    with _base() as con:
        (n,) = con.execute(
            "SELECT COUNT(*) FROM ordres WHERE id_courtier IS NOT NULL AND horodatage >= ?",
            (debut_du_jour,),
        ).fetchone()
    return n


def derniers_evenements(n: int = 20) -> list[tuple[str, str, str]]:
    with _base() as con:
        return con.execute(
            "SELECT horodatage, niveau, message FROM evenements ORDER BY id DESC LIMIT ?", (n,)
        ).fetchall()


def debut_des_regles(regles: str) -> datetime:
    """Date à laquelle cette version des règles a été vue pour la première fois (enregistrée au besoin)."""
    with _base() as con:
        con.execute("INSERT OR IGNORE INTO versions (regles, depuis) VALUES (?, ?)", (regles, _maintenant()))
        (depuis,) = con.execute("SELECT depuis FROM versions WHERE regles = ?", (regles,)).fetchone()
    return datetime.fromisoformat(depuis)


def alertes_a_etiqueter(regles: str, depuis: datetime, n: int) -> list[tuple]:
    """Alertes pas encore étiquetées, publiées depuis `depuis`, les plus proches de l'expiration d'abord."""
    with _base() as con:
        return con.execute(
            "SELECT id_news, symboles, titre, COALESCE(resume, '') FROM fiches "
            "WHERE regles = ? AND note >= ? AND publiee_le >= ? "
            "AND id_news NOT IN (SELECT id_news FROM etiquettes) ORDER BY publiee_le ASC LIMIT ?",
            (regles, SEUIL, depuis.isoformat(timespec="seconds"), n),
        ).fetchall()


def tirage_aleatoire(depuis: datetime, n: int) -> list[tuple]:
    """Tirage au hasard parmi TOUTES les news publiées depuis `depuis`, quelle que soit leur note,
    et même si elles sont déjà étiquetées : seules celles déjà tirées au hasard sont exclues.

    C'est indispensable : si le tirage ignorait les news déjà étiquetées comme alertes, il ne contiendrait
    presque plus jamais de news signalées, et le taux de ratés serait gonflé jusqu'à 100 %.
    Renvoie (id_news, codes, titre, résumé, déjà étiquetée).
    """
    with _base() as con:
        return [(id_news, symboles, titre, resume, bool(deja)) for id_news, symboles, titre, resume, deja in con.execute(
            "SELECT f.id_news, f.symboles, f.titre, COALESCE(f.resume, ''), e.id_news IS NOT NULL FROM fiches f "
            "LEFT JOIN etiquettes e ON e.id_news = f.id_news "
            "WHERE f.publiee_le >= ? AND (e.tirage IS NULL OR e.tirage != 'aleatoire') ORDER BY RANDOM() LIMIT ?",
            (depuis.isoformat(timespec="seconds"), n))]


def marquer_tiree_au_hasard(id_news: int) -> None:
    """Une news déjà étiquetée vient d'être tirée au hasard : elle entre dans le tirage sans nouvelle question."""
    with _base() as con:
        con.execute("UPDATE etiquettes SET tirage = 'aleatoire' WHERE id_news = ?", (id_news,))


def etiquettes_detaillees() -> list[tuple]:
    """Toutes tes étiquettes avec leur fiche :
    (id_news, importante, tirage, liste des géants, note, version, publiée le, codes, titre, résumé)."""
    with _base() as con:
        return [(id_news, bool(importante), tirage, geants, note, regles, publiee_le, symboles or "",
                 titre or "", resume or "")
                for id_news, importante, tirage, geants, note, regles, publiee_le, symboles, titre, resume
                in con.execute(
                    "SELECT e.id_news, e.importante, e.tirage, e.geants, f.note, f.regles, f.publiee_le, "
                    "f.symboles, f.titre, f.resume FROM etiquettes e JOIN fiches f ON f.id_news = e.id_news")]


def nb_alertes_depuis(regles: str, depuis: datetime) -> int:
    with _base() as con:
        (n,) = con.execute(
            "SELECT COUNT(*) FROM fiches WHERE regles = ? AND note >= ? AND publiee_le >= ?",
            (regles, SEUIL, depuis.isoformat(timespec="seconds"))).fetchone()
    return n


def enregistrer_etiquette(id_news: int, importante: bool, tirage: str | None, geants: str) -> None:
    """Enregistre ton étiquette avec la liste des géants en vigueur.

    Si la news était déjà étiquetée (étiquette à revoir), on garde son tirage d'origine.
    """
    with _base() as con:
        con.execute(
            "INSERT INTO etiquettes (id_news, importante, etiquete_le, tirage, geants) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(id_news) DO UPDATE SET importante = excluded.importante, "
            "etiquete_le = excluded.etiquete_le, geants = excluded.geants",
            (id_news, int(importante), _maintenant(), tirage, geants))


def corriger_etiquette(debut_titre: str, importante: bool, geants: str) -> list[str]:
    """Corrige une étiquette déjà donnée, retrouvée par le début de son titre, et trace la correction.

    Ne modifie rien si plusieurs news correspondent : renvoie alors leurs titres.
    """
    correction = None
    with _base() as con:
        trouvees = con.execute(
            "SELECT e.id_news, f.titre, e.importante FROM etiquettes e JOIN fiches f ON f.id_news = e.id_news "
            "WHERE lower(substr(f.titre, 1, length(?))) = lower(?)", (debut_titre, debut_titre),
        ).fetchall()
        if len(trouvees) == 1:
            id_news, titre, avant = trouvees[0]
            con.execute("UPDATE etiquettes SET importante = ?, etiquete_le = ?, geants = ? WHERE id_news = ?",
                        (int(importante), _maintenant(), geants, id_news))
            correction = (titre, "o" if avant else "n", "o" if importante else "n")
    if correction:   # après la fermeture de la base : noter() ouvre sa propre connexion
        titre, avant, apres = correction
        noter("CORRECTION", f"Étiquette corrigée : {avant} -> {apres} | {titre}")
    return [titre for _, titre, _ in trouvees]


def derniere_verification_geants() -> datetime | None:
    with _base() as con:
        (valeur,) = con.execute("SELECT MAX(horodatage) FROM evenements WHERE niveau = 'GEANTS'").fetchone()
    return datetime.fromisoformat(valeur) if valeur else None


# --- Reclassement : rejouer les règles actuelles sur toute l'archive -------------------------

def fiches_archivees() -> list[tuple]:
    """Toutes les fiches : (id_news, titre, résumé, codes, version, note, thème, sentiment, mots)."""
    with _base() as con:
        return con.execute(
            "SELECT id_news, COALESCE(titre, ''), COALESCE(resume, ''), COALESCE(symboles, ''), regles, "
            "note, theme, sentiment, mots FROM fiches"
        ).fetchall()


def fiches_d_une_autre_version(regles: str) -> int:
    with _base() as con:
        (n,) = con.execute("SELECT COUNT(*) FROM fiches WHERE regles IS NOT ?", (regles,)).fetchone()
    return n


def appliquer_classement(classements: list[tuple]) -> None:
    """classements : (note, thème, sentiment, mots, version, id_news)."""
    with _base() as con:
        con.executemany(
            "UPDATE fiches SET note = ?, theme = ?, sentiment = ?, mots = ?, regles = ? WHERE id_news = ?",
            classements)


def fiches_abimees() -> list[tuple[int, str]]:
    """Fiches dont les codes ont été coupés à 100 caractères par les versions 2 à 7."""
    with _base() as con:
        return con.execute("SELECT id_news, publiee_le FROM fiches WHERE length(symboles) = 100").fetchall()


def reparer_codes(corrections: list[tuple[str, int]]) -> None:
    """corrections : (codes complets, id_news)."""
    with _base() as con:
        con.executemany("UPDATE fiches SET symboles = ? WHERE id_news = ?", corrections)


def etiquettes_par_tirage() -> dict[str, int]:
    with _base() as con:
        return {str(tirage): n for tirage, n in con.execute("SELECT tirage, COUNT(*) FROM etiquettes GROUP BY tirage")}
