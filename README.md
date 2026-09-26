# Bot de trading (paper)

Une « entreprise virtuelle » qui trade sur un compte paper Alpaca (argent fictif) :

- une stratégie bête pour faire tourner la tuyauterie (moyenne mobile 50 jours contre 200 jours sur SPY) ;
- un risk manager aux limites codées en dur, avec des montants en Decimal (jamais en float) ;
- un seul module qui peut passer des ordres ;
- un veilleur qui note les news du marché avec des règles, sans IA, et qui ne touche jamais aux ordres ;
- un outil de mesure pour comparer les règles avec ton propre jugement ;
- un journal (`journal.db`) qui trace tout.

## Installation (Windows)

1. Crée un compte gratuit sur alpaca.markets, passe en Paper Trading et génère une clé API.
2. Dans un terminal, dans ce dossier :

   ```
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   copy .env.example .env
   notepad .env
   ```

3. Colle tes deux clés paper dans `.env`, puis enregistre.

## Commandes

Sous Windows, écris `.venv\Scripts\python` à la place de `python`.

| Commande | Effet |
|---|---|
| `python -m pytest` | lance tous les tests |
| `python main.py` | une réunion : lit le compte, applique la stratégie, passe les ordres acceptés, puis lance le veilleur |
| `python main.py --veille` | lance seulement le veilleur et affiche son top 10 (marche même bourse fermée) |
| `python main.py --fiches` | affiche en entier les news signalées par les règles actuelles |
| `python main.py --etiqueter` | tu notes toi-même des news (o/n), à l'aveugle : c'est la vérité de terrain |
| `python main.py --mesure` | compare les règles avec tes étiquettes : précision, couverture et ratés, avec fourchettes |
| `python main.py --corriger "Début du titre" n` | corrige une faute de frappe dans une étiquette (o ou n) |
| `python main.py --reclasser` | relit les 7 derniers jours chez Alpaca, répare les fiches abîmées, rejoue les règles actuelles sur toute l'archive |
| `python main.py --geants-verifies` | note dans le journal que la liste des géants vient d'être vérifiée |
| `python main.py --journal` | affiche les 20 derniers événements |
| `python main.py --coupe-circuit` | crée le fichier `STOP`, puis ferme VRAIMENT toutes les positions |
| `python main.py --test-code-sortie` | s'arrête exprès avec le code 2, pour vérifier que `lancer.bat` le transmet |

## Horaires de bourse

Le bot ne suppose aucun horaire. Il demande à Alpaca si la bourse est ouverte (`get_clock().is_open`) :
l'horloge d'Alpaca connaît les changements d'heure et les jours fériés américains. Bourse fermée, le risk manager
refuse tout ordre.

À Paris, l'ouverture varie : 15h30-22h en temps normal, mais 14h30-21h les semaines où l'Europe et les
États-Unis ne changent pas d'heure le même jour (du 26 au 30 octobre 2026, du 15 au 26 mars 2027). La réunion
automatique tourne donc à 20h30, heure de Paris : c'est dans la séance toute l'année. Un jour férié ou de clôture
anticipée (Thanksgiving le 26 novembre 2026, clôture à 19h le 27), la réunion tourne mais aucun ordre ne part.

La perte du jour n'est vérifiée qu'une fois par jour, pendant la réunion de 20h30 : entre deux réunions, rien ne
surveille le compte.

## Coupe-circuit

`--coupe-circuit` n'est pas un test : il crée d'abord le fichier `STOP`, puis ferme toutes les positions du compte
paper et annule les ordres en attente. Bourse fermée, les ordres de fermeture partent à l'ouverture suivante.
Il se déclenche aussi tout seul si la perte du jour atteint la limite ci-dessous.

- Tant que `STOP` existe, aucun ordre de la stratégie ne peut partir : c'est vérifié juste avant chaque envoi,
  pas seulement au début de la réunion.
- Si la fermeture échoue, le journal affiche « COUPE-CIRCUIT INCOMPLET » et la commande s'arrête avec le code 2 :
  des positions sont peut-être encore ouvertes, relance `--coupe-circuit` (il reste relançable quand `STOP` existe).
- Pour relancer le bot : `del STOP`.

## Données invalides

Si un chiffre lu chez Alpaca est illisible, infini, nul ou négatif (capital, capital de la veille, valeur d'une
position), la réunion ne passe aucun ordre et ne vend rien : une ligne ALERTE au journal, et c'est à toi de
regarder. On ne liquide jamais sur la foi d'une donnée fausse.

## Limites du risk manager

Valeurs actuelles, écrites en dur dans `risque.py` :

- Liste blanche : QQQ, SPY
- Maximum par ligne : 5 % du capital
- Maximum par ordre : 10 000 $
- Positions ouvertes au maximum : 5
- Ordres par jour au maximum : 10
- Perte du jour qui déclenche le coupe-circuit : 2 %

Avec la liste blanche actuelle, ces filets ne servent presque jamais (10 % du capital exposé au maximum) : ce sont
des protections contre un bug. Chacune est exercée par un test, y compris les cas pile à la limite. Une limite se
change uniquement en éditant `risque.py` à la main. Mets aussi cette liste à jour : sinon `pytest` échoue
(`tests/test_readme.py`).

## Le veilleur

Il lit les news du marché (Benzinga via Alpaca, offre gratuite), parues depuis son dernier passage : au moins
24h, au plus 4 jours, donc le lundi il rattrape le week-end. Il lit jusqu'à 2000 news par passage, et te prévient
si cette limite est atteinte ou si sa dernière veille date de plus de 4 jours. Chaque news est rangée sous son
identifiant unique : un doublon n'est jamais compté deux fois.

Il note d'abord selon QUI est concerné, grâce aux codes boursiers collés par Benzinga, puis selon les mots-clés :

| Note | Quand |
|---|---|
| 5 | news « marché » (codes SPY, VOO, IVV, QQQ, DIA, IWM, TLT, IEF, SHY) avec un mot macro dans le titre |
| 4 | un géant nommé dans le titre, avec un événement d'entreprise (résultats, dégradation, procès…) |
| 3 | news marché avec un mot macro ou de marché ailleurs ; géant nommé sans événement ; news sans code avec un mot macro dans le titre |
| 2 | news marché sans mot-clé ; news sans code avec un mot de marché dans le titre |
| 1 | autre entreprise, crypto, ou rien de pertinent |

Seuil d'alerte : une news est « signalée » si sa note ≥ 4. C'est une règle, donc elle vit dans `veilleur.py`
(`SEUIL`), et c'est la même pour le message du veilleur, `--fiches` et `--mesure`.

### Les géants

Géants (13) : Nvidia, Apple, Microsoft, Alphabet, Amazon, Broadcom, Meta, Micron, Tesla, AMD, Berkshire, Eli Lilly, JPMorgan

- Règle : un nom entre dans la liste au-dessus de 1,3 % du S&P 500 et en sort sous 1,1 %. Cet écart évite qu'un
  titre qui oscille autour de 1,2 % change la liste d'un mois sur l'autre.
- Source : dépôt officiel de SPY auprès de la SEC du 30/06/2026, poids recalculés au 25/09/2026.
- Une news ne compte comme « géant » que si le titre le nomme (« Google Cloud… » compte pour Alphabet,
  « Metals Rally… » ne compte pas pour Meta).
- Vérification mensuelle : ouvre chartrow.com/quote/spy/holdings (poids estimés du jour) et applique la règle.
  Si rien ne change, lance `--geants-verifies`. Si un nom entre ou sort, modifie `GEANTS` dans `veilleur.py`
  et la ligne ci-dessus, puis lance `pytest`. Le veilleur te prévient si la dernière vérification date de plus
  de 35 jours (la date est un événement du journal, jamais écrasé par une mise à jour).

### Version des règles

C'est une empreinte calculée automatiquement sur l'arbre syntaxique de `veilleur.py`. Commentaires, docstrings,
lignes vides, mise en forme et fins de ligne ne la changent pas ; un vrai changement de règle (mot-clé, géant,
seuil, logique de notation) la change toujours, et toute l'archive est reclassée au passage suivant. Une nouvelle
version de Python peut aussi la changer : c'est rare, et dans le bon sens d'erreur.

Chaque fiche garde son titre, ses codes complets, sa date et son résumé, pour pouvoir rejouer n'importe quelles
règles (ou une IA) sur les mêmes news. `--reclasser` sert aussi de détecteur : une fiche déjà classée par les
règles actuelles doit retrouver exactement le même classement, sinon il affiche un avertissement.

## Étiquetage et mesure

La question posée pour chaque étiquette, toujours la même, mot pour mot :

> Cette news peut-elle faire bouger TOUT le marché américain, ou l'un des géants du S&P 500 ?

Tu réponds o ou n, sans possibilité de passer : les news qu'on passerait seraient les ambiguës, justement celles
où les règles et la vérité divergent le plus. La règle du doute :

> Dans le doute, réponds n : « o » veut dire « clairement important ».

Les exemples du guide ne recopient pas les mots-clés des règles : ils citent aussi ce que les règles ne savent
pas voir (une guerre, la faillite d'une grande banque, une interdiction visant un géant, le départ du patron
d'un géant). Sinon ta vérité de terrain ne verrait que ce que les règles voient déjà.

Tu n'étiquettes que des news de 7 jours au plus : sur une news plus vieille, tu sais déjà si le marché a bougé.
Chaque séance de `--etiqueter` prend, sans jamais te montrer la note des règles, et affiche mélangés :

- un tirage au hasard parmi TOUTES les news fraîches, quelle que soit leur note. Une news déjà étiquetée qui est
  tirée entre dans le tirage sans nouvelle question, au moment où la séance l'atteint : une séance arrêtée avec q
  reste ainsi un échantillon au hasard. Seul ce tirage sert à mesurer les ratés : il ne dépend d'aucune règle,
  donc il reste valable quand les règles changent. Les étiquettes « aleatoire » de la v8, tirées sans limite de
  7 jours et avec un défaut corrigé depuis, ont été renommées « aleatoire_v8 » et ne comptent plus ;
- les étiquettes à revoir : chaque étiquette garde la liste des géants du jour où tu l'as donnée ; si un géant
  de la news entre ou sort de la liste, l'étiquette est écartée de la mesure et reproposée tant que la news est
  fraîche ;
- les alertes publiées depuis la mise en place des règles actuelles, pas encore étiquetées, les plus proches de
  l'expiration d'abord (20 par séance au maximum). La sélection dépend de l'âge des news, jamais de leur contenu.
  S'il y a plus de 20 alertes par jour, fais deux séances : sinon la couverture baisse (la mesure reste juste,
  mais repose sur moins de news).

`--mesure` affiche la précision (part des alertes vraiment importantes) avec sa couverture (combien d'alertes
sont étiquetées sur toutes celles signalées depuis la mise en place des règles), la part de news importantes et
le taux de ratés, chacun avec sa fourchette à 95 % (méthode de Wilson). Avec 30 news importantes tirées au
hasard, le taux de ratés donne un premier ordre de grandeur (la fourchette fait encore environ ±14 points) : si
une news sur 20 est importante, ça fait environ 600 étiquettes.

`--corriger` sert seulement à réparer une faute de frappe : une étiquette changée après avoir vu les notes des
règles n'est plus à l'aveugle. Il refuse si plusieurs titres correspondent, et chaque correction est tracée dans
le journal (ancienne et nouvelle valeur).

## Gel du code

Le gel commence avec la v8.2, pour deux semaines : on ne touche plus à `veilleur.py`, au guide ni à la question.
Seule exception, un correctif bloquant, en sachant que toucher `veilleur.py` redémarre la mesure de précision.
Deux semaines donnent une précision exploitable, pas encore un taux de ratés : il continue de se construire
ensuite, puisque les étiquettes tirées au hasard survivent aux changements de règles (sauf changement de la
liste des géants).

Chaque revue reçoit le zip complet et le fichier `CHANGEMENTS.md`, et ne remonte que les points bloquants
(bug, sécurité, mesure faussée). Le reste va dans une liste pour plus tard.

## Automatiser (Windows)

La réunion automatique passe par `lancer.bat`, qui ajoute tout ce que le bot affiche à `bot.log`, précédé de la
date, y compris un plantage au démarrage, et transmet le code de sortie au Planificateur. Pour créer (ou recréer)
la tâche :

```
Unregister-ScheduledTask BotTrading -Confirm:$false -ErrorAction SilentlyContinue
$action = New-ScheduledTaskAction -Execute "$HOME\bot-trading\lancer.bat" -WorkingDirectory "$HOME\bot-trading"
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 20:30
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName "BotTrading" -Action $action -Trigger $trigger -Settings $settings
```

- Déclencheur hebdomadaire du lundi au vendredi : un déclencheur « Quotidien » tournerait aussi le week-end.
- Sur un portable, la tâche démarre même sur batterie. Si le PC était éteint à 20h30, la réunion tourne dès
  qu'il se rallume : la stratégie ne saute pas son jour, et deux réunions le même jour ne passent jamais deux fois
  le même ordre (testé).
- Codes de sortie (`LastTaskResult`) : 0 si tout va bien, 1 en cas d'erreur, 2 si le coupe-circuit est incomplet.
  Pour vérifier une fois que `lancer.bat` transmet bien le code :
  `cmd /c "$HOME\bot-trading\lancer.bat" --test-code-sortie; $LASTEXITCODE` doit afficher 2.

Linux ou macOS : `crontab -e`, puis
`30 20 * * 1-5 cd /chemin/vers/bot-trading && .venv/bin/python main.py >> bot.log 2>&1`

## Mettre à jour le projet

```
Expand-Archive -Path "$HOME\Downloads\bot-trading-v8.2.zip" -DestinationPath $HOME -Force
```

Adapte le numéro de version. `.env`, `journal.db`, `bot.log`, `STOP` et `.venv` ne sont pas dans le zip : ils ne
sont jamais écrasés. Deux limites, qui disparaîtront avec git : les fichiers de code que tu as modifiés toi-même
sont remplacés (préviens Claude avant), et un fichier supprimé dans une nouvelle version reste chez toi.

## Règles de sécurité

- `.env` n'est jamais versionné (voir `.gitignore`) et ne se colle jamais dans un chat.
- Seul `courtier.py` touche au client de trading d'Alpaca, et toujours avec `paper=True`. C'est vérifié par
  `pytest` (`tests/test_securite.py`).
- Les montants lus chez Alpaca arrivent en texte et sont convertis directement en Decimal, sans passer par float.
- Les news sont des entrées non fiables : les caractères de contrôle sont retirés avant stockage et affichage
  (les blancs invisibles, eux, deviennent des espaces, pour ne pas coller les mots).
- Une erreur du courtier pendant un ordre est tracée dans le journal, aucun autre ordre ne part pendant cette
  réunion, et la veille tourne quand même.
- SQL : toutes les requêtes qui contiennent des données passent par des paramètres `?`. Seule exception : les noms
  de colonnes lors de la mise à niveau de la base, vérifiés contre une liste blanche (erreur sinon).
- Future IA du veilleur : sa sortie sera validée par du code (un entier de 1 à 5, sinon rejet) et elle n'aura accès
  à rien d'autre. Au pire une mauvaise note, jamais une action.
- Ce README est vérifié contre le code par `pytest` (`tests/test_readme.py`).
