"""Une « réunion » du bot : lit le compte, vérifie les risques, applique la stratégie, puis lance le veilleur.

Usage :
    python main.py                                une réunion (trading + veille)
    python main.py --veille                       seulement le veilleur, avec son top 10
    python main.py --fiches                       les news signalées, en entier (règles actuelles)
    python main.py --etiqueter                    TU notes des news à la main (la vérité de terrain)
    python main.py --mesure                       compare les règles avec tes étiquettes
    python main.py --corriger "Début du titre" n  corrige une étiquette déjà donnée
    python main.py --reclasser                    répare l'archive et rejoue les règles actuelles dessus
    python main.py --geants-verifies              note dans le journal que la liste des géants est vérifiée
    python main.py --journal                      les 20 derniers événements
    python main.py --coupe-circuit                crée le fichier STOP, puis ferme toutes les positions (paper)
    python main.py --test-code-sortie             s'arrête exprès avec le code 2 (vérifie lancer.bat)
"""
import argparse
import random
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import config
import courtier
import donnees
import journal
import mesure
import strategie
import veilleur
from risque import EtatCompte, donnees_valides, valider, verifier_coupe_circuit

VERIFICATION_GEANTS_MAX = timedelta(days=35)


# --- Coupe-circuit ----------------------------------------------------------------------------

def declencher_coupe_circuit(motif: str) -> None:
    # STOP d'abord : même si la suite plante, plus aucun ordre de la stratégie ne peut partir.
    config.FICHIER_STOP.write_text(motif, encoding="utf-8")
    journal.noter("CRITIQUE", f"Coupe-circuit : {motif}. Fichier STOP créé : plus aucun ordre ne peut partir.")
    try:
        courtier.tout_fermer()
    except Exception as erreur:
        journal.noter("CRITIQUE", f"COUPE-CIRCUIT INCOMPLET : la fermeture a échoué ({type(erreur).__name__} : "
                                  f"{erreur}). Des positions sont peut-être encore ouvertes. "
                                  "Relance  python main.py --coupe-circuit")
        raise SystemExit(2)
    journal.noter("CRITIQUE", "Ordres de fermeture envoyés (bourse fermée : ils partiront à l'ouverture). "
                              "Supprime le fichier STOP pour relancer le bot.")


# --- Archive du veilleur ------------------------------------------------------------------------

def reclasser_archive(reparer: bool = False) -> str:
    """Rejoue les règles actuelles sur toute l'archive. Renvoie un résumé de ce qui a été fait.

    Avec reparer=True (commande --reclasser), on répare d'abord ce qui est stocké :
    1. les news des 7 derniers jours sont relues chez Alpaca, jour par jour, et réenregistrées en entier
       (textes abîmés par l'ancien nettoyer(), codes et classement). Ce sont justement celles que
       --etiqueter peut encore te proposer ;
    2. les fiches plus anciennes aux codes coupés à 100 caractères (versions 2 à 7) récupèrent leurs codes.
    """
    messages, reparees = [], set()
    if reparer:
        maintenant = datetime.now(timezone.utc)
        relues = []
        for jours in range(mesure.FRAICHEUR.days, 0, -1):
            debut = maintenant - timedelta(days=jours)
            relues += veilleur.fiches_depuis(donnees.news_entre(debut, debut + timedelta(days=1), veilleur.MAX_NEWS))
        journal.enregistrer_fiches(relues)
        reparees = {f.id_news for f in relues}
        messages.append(f"{len(relues)} news des 7 derniers jours relues et réenregistrées")

        abimees = [(id_news, publiee_le) for id_news, publiee_le in journal.fiches_abimees() if id_news not in reparees]
        if abimees:
            ids = {id_news for id_news, _ in abimees}
            corrections = []
            for jour in sorted({publiee_le[:10] for _, publiee_le in abimees}):
                debut = datetime.fromisoformat(jour).replace(tzinfo=timezone.utc)
                for n in donnees.news_entre(debut, debut + timedelta(days=1), veilleur.MAX_NEWS):
                    if int(n.id) in ids:
                        corrections.append((veilleur.nettoyer(",".join(n.symbols or []), 2000), int(n.id)))
            journal.reparer_codes(corrections)
            reparees |= {id_news for _, id_news in corrections}
            messages.append(f"{len(corrections)} fiches plus anciennes aux codes tronqués réparées sur {len(abimees)}")

    version = veilleur.VERSION_REGLES
    classements, ecarts = [], 0
    for id_news, titre, resume, symboles, regles, note, theme, sentiment, mots in journal.fiches_archivees():
        nouveau = veilleur.reclasser(titre, resume, symboles)
        # Détecteur : une fiche déjà classée par ces règles doit retrouver exactement le même classement.
        # Sinon, ce qui est stocké n'est pas ce qui a été noté (troncature, nettoyage…).
        # Une fiche qu'on vient de réparer change de classement normalement : on ne la compte pas.
        if regles == version and id_news not in reparees and nouveau != (note, theme, sentiment, mots):
            ecarts += 1
        classements.append((*nouveau, version, id_news))
    journal.appliquer_classement(classements)
    messages.append(f"{len(classements)} fiches reclassées avec les règles {version}")
    if ecarts:
        messages.append(f"ATTENTION : {ecarts} fiches déjà classées par ces règles changent de classement : "
                        "ce qui est stocké ne correspond pas à ce qui a été noté")
    return " | ".join(messages)


def _archive_a_jour() -> None:
    """Si les règles ont changé depuis le dernier classement, toute l'archive est reclassée.

    C'est aussi là qu'on note la date de mise en place des règles actuelles, dès leur premier usage.
    """
    journal.debut_des_regles(veilleur.VERSION_REGLES)
    if journal.fiches_d_une_autre_version(veilleur.VERSION_REGLES):
        journal.noter("RECLASSEMENT", reclasser_archive())


def veille(afficher: bool = False) -> None:
    """Le veilleur lit les news depuis son dernier passage, les note et les archive.

    Il ne touche à aucun ordre.
    """
    _archive_a_jour()
    maintenant = datetime.now(timezone.utc)
    derniere = journal.derniere_veille()
    depuis = veilleur.fenetre_de_lecture(maintenant, derniere)
    news = donnees.news_depuis(depuis, veilleur.MAX_NEWS)
    fiches = veilleur.fiches_depuis(news)
    nouvelles = journal.enregistrer_fiches(fiches)
    signalees = sum(1 for f in fiches if f.note >= veilleur.SEUIL)
    heures = (maintenant - depuis).total_seconds() / 3600
    message = (f"{len(fiches)} news lues sur les {heures:.0f} dernières heures, {nouvelles} nouvelles, "
               f"{signalees} signalées (note ≥ {veilleur.SEUIL})")
    if len(news) >= veilleur.MAX_NEWS:
        message += f" | limite de {veilleur.MAX_NEWS} atteinte : les plus anciennes n'ont pas été lues"
    trou = veilleur.trou_non_lu(maintenant, derniere)
    if trou:
        jours = f"{trou.total_seconds() / 86400:.1f}".replace(".", ",")
        message += (f" | ATTENTION : la dernière veille date de plus de 4 jours, environ "
                    f"{jours} jours de news n'ont pas été lus")
    verifiee = journal.derniere_verification_geants()
    if verifiee is None or maintenant - verifiee > VERIFICATION_GEANTS_MAX:
        message += (" | ATTENTION : la liste des géants n'a pas été vérifiée depuis plus de 35 jours (ou jamais) : "
                    "vérifie-la (procédure dans le README), puis lance --geants-verifies")
    journal.noter("VEILLE", message)
    if afficher:
        for f in fiches[:10]:
            print(f"  [{f.note}] {f.theme:<8} | {f.sentiment:<7} | {f.symboles[:12]:<12} | {f.titre[:70]}")


# --- Étiquetage et mesure -----------------------------------------------------------------------

GUIDE = f"""{mesure.DEFINITION_O}
Les géants aujourd'hui : {", ".join(veilleur.NOMS_AFFICHES)}.
  o = oui, par exemple : une décision de la Fed, un chiffre d'inflation ou d'emploi, une guerre ou une attaque,
      la faillite d'une grande banque, une interdiction ou une grosse amende visant un géant, le départ du
      patron d'un géant, les résultats trimestriels d'un géant.
  n = non, par exemple : une petite entreprise, les cryptos, un article de conseils, une nouveauté produit mineure.
{mesure.REGLE_DU_DOUTE}
  q = arrêter (tout ce que tu as répondu est sauvegardé, tu reprendras plus tard).
La note des règles est cachée exprès, et les news sont mélangées, pour ne pas t'influencer."""

MAX_ALERTES_PAR_SEANCE = 20
TIRAGE_PAR_SEANCE = 20


def composer_seance(maintenant: datetime) -> list[tuple]:
    """Choisit les news de la séance, mélangées. Renvoie (id_news, codes, titre, résumé, tirage, action).

    action vaut « demander » (tu réponds), « marquer » (déjà étiquetée et tirée au hasard : elle entre dans le
    tirage sans question) ou « demander_et_marquer » (étiquette à revoir tirée au hasard).
    Rien n'est enregistré ici : chaque news n'est marquée ou étiquetée que quand la séance l'atteint. Une
    séance mélangée arrêtée n'importe où reste ainsi un échantillon au hasard.

    1. Un tirage au hasard parmi TOUTES les news fraîches, même déjà étiquetées.
    2. Les étiquettes à revoir (un géant de la news est entré ou sorti de la liste), si la news est fraîche.
    3. Les alertes fraîches publiées depuis la mise en place des règles, pas encore étiquetées,
       les plus proches de l'expiration d'abord.
    La sélection dépend de l'âge des news, jamais de leur contenu.
    """
    geants = veilleur.CODES_GEANTS
    frais = maintenant - mesure.FRAICHEUR
    seance, vues = [], set()
    a_revoir = {}   # id_news -> (codes, titre, résumé, tirage d'origine)
    for (id_news, _, tirage, geants_etiquette, _, _, publiee_le, symboles, titre, resume) in journal.etiquettes_detaillees():
        if datetime.fromisoformat(publiee_le) >= frais and mesure.a_revoir(symboles, geants_etiquette, geants):
            a_revoir[id_news] = (symboles, titre, resume, tirage)

    for id_news, symboles, titre, resume, deja in journal.tirage_aleatoire(frais, TIRAGE_PAR_SEANCE):
        if not deja:
            action = "demander"
        elif id_news in a_revoir:
            action = "demander_et_marquer"
        else:
            action = "marquer"
        seance.append((id_news, symboles, titre, resume, "aleatoire", action))
        vues.add(id_news)

    for id_news, (symboles, titre, resume, tirage) in a_revoir.items():
        if id_news not in vues:
            seance.append((id_news, symboles, titre, resume, tirage, "demander"))
            vues.add(id_news)

    debut_regles = journal.debut_des_regles(veilleur.VERSION_REGLES)
    alertes = 0
    for id_news, symboles, titre, resume in journal.alertes_a_etiqueter(
            veilleur.VERSION_REGLES, max(debut_regles, frais), MAX_ALERTES_PAR_SEANCE + len(vues)):
        if id_news not in vues and alertes < MAX_ALERTES_PAR_SEANCE:
            seance.append((id_news, symboles, titre, resume, "alerte", "demander"))
            vues.add(id_news)
            alertes += 1

    random.shuffle(seance)   # l'ordre ne doit rien trahir, et une séance coupée reste un échantillon au hasard
    return seance


def etiqueter() -> None:
    _archive_a_jour()
    seance = composer_seance(datetime.now(timezone.utc))
    a_demander = sum(1 for ligne in seance if ligne[5] != "marquer")
    if not seance:
        print("Rien à étiqueter pour l'instant : lance d'abord  python main.py --veille")
        return
    print(GUIDE)
    liste = mesure.liste_en_texte(veilleur.CODES_GEANTS)
    faites, numero = 0, 0
    try:
        for id_news, symboles, titre, resume, tirage, action in seance:
            if action == "marquer":            # déjà étiquetée : entre dans le tirage quand la séance l'atteint
                journal.marquer_tiree_au_hasard(id_news)
                continue
            numero += 1
            print(f"\n[{numero}/{a_demander}] {titre}")
            codes = symboles if len(symboles) <= 120 else symboles[:120] + "…"
            print(f"    Codes : {codes or '-'}")
            if resume:
                print(f"    {resume[:300]}")
            reponse = ""
            while reponse not in ("o", "n", "q"):
                reponse = input("    Ta réponse (o/n/q) : ").strip().lower()
            if reponse == "q":
                break
            journal.enregistrer_etiquette(id_news, reponse == "o", tirage, liste)
            if action == "demander_et_marquer":
                journal.marquer_tiree_au_hasard(id_news)
            faites += 1
    except (KeyboardInterrupt, EOFError):
        print()
    print(f"\n{faites} news étiquetées et sauvegardées. Lance  python main.py --mesure  pour voir le score.")


def _accord(n: int, singulier: str, pluriel: str) -> str:
    return f"{n} {singulier if n <= 1 else pluriel}"


def _pourcent(x: float) -> str:
    return f"{x * 100:.0f} %"


def _fourchette(succes: int, total: int) -> str:
    bas, haut = mesure.wilson(succes, total)
    return f"entre {bas * 100:.0f} et {haut * 100:.0f} %"


def afficher_mesure() -> None:
    _archive_a_jour()
    version = veilleur.VERSION_REGLES
    debut_regles = journal.debut_des_regles(version)
    etiquettes, a_revoir = [], 0
    for (_, importante, tirage, geants_etiquette, note, regles, publiee_le, symboles, _, _) in journal.etiquettes_detaillees():
        if regles != version:
            continue
        if mesure.a_revoir(symboles, geants_etiquette, veilleur.CODES_GEANTS):
            a_revoir += 1
            continue
        etiquettes.append((note, importante, tirage, datetime.fromisoformat(publiee_le) >= debut_regles))
    m = mesure.mesurer(etiquettes, journal.nb_alertes_depuis(version, debut_regles))

    print(f"Règles {version}, en place depuis le {debut_regles:%d/%m/%Y} : "
          f"une news est signalée si sa note est ≥ {veilleur.SEUIL}.")
    print("Fourchettes à 95 % : la vraie valeur a 95 chances sur 100 d'être dedans.")
    if m.precision is not None:
        print(f"- Précision : {_pourcent(m.precision)} ({_fourchette(m.alertes_justes, m.alertes)}), "
              f"{_accord(m.fausses_alertes, 'fausse alerte', 'fausses alertes')}.")
    print(f"  Couverture : {_accord(m.alertes, 'alerte étiquetée', 'alertes étiquetées')} sur "
          f"{_accord(m.alertes_population, 'signalée', 'signalées')} depuis le {debut_regles:%d/%m} "
          "(début de ces règles).")
    if m.tirees:
        print(f"- Tirage au hasard : {m.tirees} news, dont "
              f"{_accord(m.importantes_tirees, 'importante', 'importantes')} pour toi "
              f"({_pourcent(m.part_importantes)}, {_fourchette(m.importantes_tirees, m.tirees)}).")
    if m.taux_de_rates is not None:
        print(f"- Ratés : parmi {_accord(m.importantes_tirees, 'news importante tirée', 'news importantes tirées')}"
              f" au hasard, {_accord(m.ratees_tirees, 'ratée', 'ratées')} par les règles, "
              f"soit {_pourcent(m.taux_de_rates)} ({_fourchette(m.ratees_tirees, m.importantes_tirees)}).")
    manque = mesure.IMPORTANTES_MIN - m.importantes_tirees
    if manque > 0:
        print(f"  Pour un premier ordre de grandeur des ratés, il faut {mesure.IMPORTANTES_MIN} news importantes "
              f"tirées au hasard : il t'en manque {manque}. Relance --etiqueter de temps en temps.")
    if a_revoir:
        print(f"- {_accord(a_revoir, 'étiquette à revoir', 'étiquettes à revoir')} (un géant de la news est entré ou "
              "sorti de la liste) : écartées de la mesure, reproposées par --etiqueter tant que la news est fraîche.")


def corriger(debut_titre: str, reponse: str) -> None:
    if reponse.lower() not in ("o", "n"):
        print("La réponse doit être o ou n.")
        return
    print("Rappel : --corriger sert à réparer une faute de frappe, pas à changer d'avis après avoir vu "
          "les notes des règles (ton étiquette ne serait plus à l'aveugle).")
    titres = journal.corriger_etiquette(debut_titre, reponse.lower() == "o",
                                        mesure.liste_en_texte(veilleur.CODES_GEANTS))
    if not titres:
        print("Aucune news étiquetée ne commence par ce texte.")
    elif len(titres) == 1:
        print(f"Étiquette corrigée en « {reponse.lower()} » : {titres[0]}")
    else:
        print("Plusieurs news correspondent, rien n'a été modifié. Précise le début du titre :")
        for titre in titres:
            print(f"  - {titre}")


# --- La réunion ---------------------------------------------------------------------------------

def reunion() -> None:
    if config.FICHIER_STOP.exists():
        journal.noter("ALERTE", "Fichier STOP présent : aucune action. Supprime-le pour relancer.")
        return

    capital, capital_veille = courtier.lire_capital()
    positions = courtier.lire_positions()
    etat = EtatCompte(capital, capital_veille, positions, courtier.marche_ouvert(),
                      journal.ordres_envoyes_aujourdhui())
    resume = ", ".join(f"{s} {v:,.0f} $" for s, v in positions.items()) or "aucune"
    journal.noter("INFO", f"Capital {capital:,.2f} $ (veille {capital_veille:,.2f} $) | "
                          f"positions : {resume} | marché {'ouvert' if etat.marche_ouvert else 'fermé'}")

    valides, motif = donnees_valides(etat)
    if not valides:
        journal.noter("ALERTE", f"Données invalides ({motif}) : aucun ordre cette réunion, et rien n'est vendu. "
                                "Vérifie ton compte Alpaca.")
        _veille_sans_bloquer()
        return

    stop, motif = verifier_coupe_circuit(etat)
    if stop:
        declencher_coupe_circuit(motif)
        return

    signaux = {s: strategie.signal_tendance(donnees.clotures_journalieres(s)) for s in strategie.SYMBOLES}
    journal.noter("INFO", f"Signaux : {signaux}")

    props = strategie.propositions(signaux, positions, capital)
    if not props:
        journal.noter("INFO", "Aucune proposition : rien à faire.")

    for p in props:
        acceptee, motif = valider(p, etat)
        id_courtier = None
        if acceptee:
            try:
                if p.sens == "achat":
                    id_courtier = courtier.acheter(p.symbole, p.montant)
                else:
                    id_courtier = courtier.vendre_tout(p.symbole)
            except courtier.ArretDUrgence:
                journal.noter("ALERTE", "Fichier STOP apparu pendant la réunion : ordre annulé, réunion arrêtée.")
                return
            except Exception as erreur:
                # L'ordre est peut-être parti, peut-être pas : on le trace, on n'en envoie plus d'autre cette
                # réunion, et la veille tourne quand même. La réunion suivante relira les vraies positions.
                journal.enregistrer_ordre(p, acceptee, f"Erreur du courtier : {type(erreur).__name__} : {erreur}", None)
                journal.noter("ERREUR", f"Ordre {p.sens} {p.symbole} : erreur du courtier ({type(erreur).__name__} : "
                                        f"{erreur}). Plus aucun ordre cette réunion. Vérifie ton compte Alpaca.")
                break
            # On met l'état à jour pour que les propositions suivantes soient contrôlées avec.
            nouvelles = dict(etat.positions)
            if p.sens == "achat":
                nouvelles[p.symbole] = nouvelles.get(p.symbole, Decimal("0")) + p.montant
            else:
                nouvelles.pop(p.symbole, None)
            etat = replace(etat, positions=nouvelles, ordres_du_jour=etat.ordres_du_jour + 1)
        journal.enregistrer_ordre(p, acceptee, motif, id_courtier)
        journal.noter("ORDRE" if acceptee else "REFUS",
                      f"{p.sens} {p.symbole} {p.montant:,.2f} $ ({p.raison}) -> {motif}")

    _veille_sans_bloquer()


def _veille_sans_bloquer() -> None:
    # Le veilleur passe APRÈS les ordres : une panne côté news ne bloque jamais le trading.
    try:
        veille()
    except Exception as erreur:
        journal.noter("ERREUR", f"Veille : {type(erreur).__name__} : {erreur}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bot de trading (paper)")
    parser.add_argument("--veille", action="store_true", help="lance seulement le veilleur et affiche son top 10")
    parser.add_argument("--fiches", action="store_true", help="news signalées en entier, règles actuelles")
    parser.add_argument("--etiqueter", action="store_true", help="tu notes des news à la main")
    parser.add_argument("--mesure", action="store_true", help="compare les règles avec tes étiquettes")
    parser.add_argument("--corriger", nargs=2, metavar=("DEBUT_DU_TITRE", "REPONSE"),
                        help="corrige une étiquette : début du titre, puis o ou n")
    parser.add_argument("--reclasser", action="store_true", help="répare l'archive et rejoue les règles actuelles")
    parser.add_argument("--geants-verifies", action="store_true",
                        help="note dans le journal que la liste des géants vient d'être vérifiée")
    parser.add_argument("--journal", action="store_true", help="affiche les 20 derniers événements")
    parser.add_argument("--coupe-circuit", action="store_true",
                        help="crée le fichier STOP, puis ferme VRAIMENT toutes les positions")
    parser.add_argument("--test-code-sortie", action="store_true",
                        help="s'arrête exprès avec le code 2, pour vérifier que lancer.bat le transmet")
    args = parser.parse_args()

    if args.etiqueter:
        etiqueter()
        return
    if args.mesure:
        afficher_mesure()
        return
    if args.corriger:
        corriger(*args.corriger)
        return
    if args.fiches:
        _archive_a_jour()
        for note, symboles, titre in journal.fiches_importantes(veilleur.VERSION_REGLES):
            print(f"{note} | {symboles or '-'} | {titre}")
        return
    if args.geants_verifies:
        journal.noter("GEANTS", f"Liste des géants vérifiée : {', '.join(veilleur.NOMS_AFFICHES)}")
        return
    if args.test_code_sortie:
        journal.noter("TEST", "Test du code de sortie : arrêt volontaire avec le code 2.")
        sys.exit(2)
    if args.journal:
        for horodatage, niveau, message in reversed(journal.derniers_evenements()):
            print(f"{horodatage} [{niveau}] {message}")
        return

    try:
        if args.coupe_circuit:
            declencher_coupe_circuit("Déclenchement manuel")
        elif args.reclasser:
            journal.noter("RECLASSEMENT", reclasser_archive(reparer=True))
        elif args.veille:
            veille(afficher=True)
        else:
            reunion()
    except Exception as erreur:
        journal.noter("ERREUR", f"{type(erreur).__name__} : {erreur}")
        sys.exit(1)


if __name__ == "__main__":
    main()
