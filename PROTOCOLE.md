# Protocole de validation du juge IA

Pré-enregistrement, écrit pendant le gel (du 26 septembre au 10 octobre 2026), avant toute construction
du juge et avant tout résultat. La date qui fait foi est celle de l'envoi sur GitHub et du message au superviseur. Code de référence : commit `bbf15c5`
(v8.2, règles `c4e6bebb` sous Python 3.14).

Ce fichier fixe tout ce qu'on pourrait être tenté de changer après avoir vu les résultats.

## 1. Définition : le prompt du juge, mot pour mot

Le juge reçoit exactement la même question, le même guide et la même règle du doute que l'humain :

> Cette news peut-elle faire bouger TOUT le marché américain, ou l'un des géants du S&P 500 ?
> Les géants aujourd'hui : Nvidia, Apple, Microsoft, Alphabet, Amazon, Broadcom, Meta, Micron, Tesla, AMD, Berkshire, Eli Lilly, JPMorgan.
> o = oui, par exemple : une décision de la Fed, un chiffre d'inflation ou d'emploi, une guerre ou une attaque,
> la faillite d'une grande banque, une interdiction ou une grosse amende visant un géant, le départ du
> patron d'un géant, les résultats trimestriels d'un géant.
> n = non, par exemple : une petite entreprise, les cryptos, un article de conseils, une nouveauté produit mineure.
> Dans le doute, réponds n : « o » veut dire « clairement important ».

- Entrées : exactement le texte montré à l'humain par --etiqueter, construit par une seule et même fonction :
  le titre complet, les codes boursiers (120 caractères au plus, suivis de « … » s'ils sont coupés) et les
  300 premiers caractères du résumé. C'est la version avec laquelle les étiquettes du gel ont été données.
- Ni Internet ni outils : le juge verrait la réaction du marché, et on limite ce qu'une injection de prompt
  pourrait détourner.
- Sortie : « o » ou « n », validée par du code. Les échecs sont triés selon leur cause :
  - erreur d'infrastructure, qui ne dépend pas du contenu de la news : limite de débit ou quota, crédit
    prépayé épuisé (quel que soit le code d'erreur renvoyé), erreur d'authentification, erreur serveur (5xx,
    surcharge comprise), coupure réseau, délai dépassé. La news est relancée plus tard, tant qu'elle est
    fraîche. Si elle expire sans verdict, elle est « jamais jugée » : exclue des calculs et comptée à part.
    C'est sans biais, puisque ces pannes ne dépendent pas du contenu ;
  - tout le reste : refus rédigé en texte, sortie invalide, réponse vide, motif d'arrêt de sécurité ou
    inhabituel, autre erreur 4xx, exception à la lecture de la réponse. La news est relancée une fois ; sans
    verdict valide, elle est « rejetée ».
- Une news rejetée compte comme un « n » du juge dans tous les calculs : les refus peuvent porter justement
  sur des sujets sensibles, comme une guerre ou une attaque, et les écarter cacherait les échecs du juge là
  où ils comptent le plus.
- Garde-fou : si plus de 2 % des news à juger finissent « jamais jugées », la validation est suspendue, et le
  tri des erreurs est vérifié avant de reprendre.
- La liste des géants fait partie du prompt : la changer, c'est changer de juge (voir section 6).

## 2. Découpage

- Mise au point du prompt : uniquement les étiquettes humaines données avant le figement du juge, dont
  toutes les étiquettes du gel.
- Figement : le prompt (texte et empreinte SHA-256) et le modèle (identifiant daté) sont figés par un
  commit, avant la première étiquette de validation.
- Validation : uniquement des étiquettes humaines données après ce commit, qui n'ont donc pas pu servir à
  régler le prompt. Deux sources : l'audit tiré selon le verdict du juge (section 3) et la mesure de
  régularité (section 4).
- Pendant la validation, la séance quotidienne d'étiquetage se compose de l'audit et des repropositions de
  régularité, mélangés et à l'aveugle (ni la note des règles ni le verdict du juge ne sont affichés).

## 3. Audit tiré selon le verdict du juge

- Le juge juge chaque news fraîche une seule fois. Son premier verdict est enregistré et n'est jamais
  remplacé : une news n'est jamais rejugée.
- Le jour de ce verdict, et ce jour-là seulement, chaque news passe un tirage indépendant, avec une
  probabilité fixée par sa strate. Une news n'est donc tirable qu'une fois.

| Strate | Probabilité de tirage | Poids théorique |
|---|---|---|
| verdict « o » du juge | 40 % | 2,5 |
| sortie rejetée | 100 % | 1 |
| verdict « n », news signalée par les règles (note ≥ 4) | 100 % | 1 |
| verdict « n », autres news | 5 % | 20 |

- La strate est enregistrée pour chaque news jugée, tirée ou non, au moment du verdict ; la probabilité de
  tirage est enregistrée avec chaque news tirée. Les strates restent exactes même si les règles changent
  ensuite.
- Des news tirées peuvent expirer sans étiquette (au-delà de 7 jours). Les poids utilisés dans les calculs
  sont donc recalculés sur les news réellement étiquetées : pour chaque strate, son effectif total (toutes
  les news jugées dans cette strate) divisé par le nombre de ses news étiquetées. Si aucune news n'expire,
  on retrouve les poids théoriques.
- Le juge ne juge jamais une news publiée avant le commit de figement : sinon il tirerait d'un coup dans le
  stock des quelque 3500 news fraîches de la semaine précédente, dont beaucoup proches de l'expiration.
- Estimations :
  - part des « o » du juge que l'humain confirme (précision) : proportion simple dans la strate « o »,
    puisque toutes ses news ont le même poids ;
  - part des « o » humains que le juge retrouve (rappel) : somme des poids des « o » humains jugés « o »
    par le juge, divisée par la somme des poids de tous les « o » humains de l'audit (poids recalculés
    comme ci-dessus). Une sortie rejetée compte comme un « n ».
- Fourchettes : bootstrap stratifié (tirage avec remise dans chaque strate), 2000 répétitions, poids
  compris, intervalle à 95 % par percentiles. Elles sont affichées avec les estimations, pour information.
- L'audit mesure aussi les règles du veilleur, poids compris : leur suivi continue pendant la validation,
  même sans le tirage uniforme.
- Charge attendue : environ 50 news par jour pendant environ un mois, dont 33 pour la strate « autres
  news » à 5 %. C'est le coût réel de la mesure de ratés rares.

## 4. Régularité de l'humain

- On repropose à l'aveugle 50 % des « o » et 5 % des « n » de l'humain, tirés au hasard, quand la news a
  entre 5 et 7 jours (le plus long délai possible sans sortir de la fenêtre de fraîcheur).
- On ne repropose que des étiquettes dont la première réponse a été donnée après le commit de figement : la
  section 2 réserve la validation à ces étiquettes-là.
- La seconde réponse va dans une table séparée. C'est toujours la première réponse qui compte dans les
  mesures.
- Régularité sur les « o » (R_o) : part des « o » reproposés que l'humain confirme. La régularité sur les
  « n » est calculée à part, pour information.
- R_o sera flatteuse, et c'est un choix prudent assumé : elle sera mesurée surtout sur des « o » que le juge
  a aussi vus, donc des cas plutôt nets, et sera plus haute que sur l'ensemble des « o » humains. Le
  critère A, qui s'appuie sur elle, est donc plus sévère que « aussi régulier que l'humain ».

## 5. Critère de validation

Le juge est validé si, sur les données de validation, les deux conditions sont vraies :

- A. la part des « o » humains que le juge retrouve est au moins égale à R_o moins 10 points ;
- B. la part des « o » du juge que l'humain confirme est au moins égale à R_o moins 10 points.

Minimums, tous les quatre obligatoires avant toute évaluation :

- 60 « o » humains dans l'audit (pour A) ;
- 60 « o » du juge vérifiés par l'humain (pour B) ;
- 60 « o » humains reproposés (pour R_o) ;
- 1000 news étiquetées dans la strate « verdict n, autres news ». Même si tous les ratés du juge échappaient
  aussi aux règles, un juge qui rate un quart des news importantes en laisserait environ 8 dans ces 1000
  news : la probabilité de n'en voir aucun est d'environ 0,04 %.

Plancher : si R_o est inférieure à 80 % au moment de l'évaluation, le juge n'est pas évalué. Une régularité
aussi basse vient de la définition, pas du juge : on retravaille d'abord le guide, ce qui fait un nouveau juge
et une nouvelle moitié de validation. Sans ce plancher, un humain irrégulier rendrait le critère trop
indulgent : avec R_o à 65 %, un juge qui rate 40 % des news importantes serait validé 3 fois sur 4.

Règles de l'évaluation :

- La décision porte sur les estimations ponctuelles. Les fourchettes sont affichées, pas utilisées pour
  décider.
- Tant que les quatre minimums ne sont pas atteints, l'outil n'affiche que les compteurs, jamais les taux.
- Une seule évaluation, dès que les quatre minimums sont atteints.
- Un échec est définitif pour ce couple prompt + modèle. Un nouveau prompt ou un nouveau modèle repart avec
  une nouvelle moitié de validation, jamais regardée.

Vérification par simulation : `tests/test_simulation_protocole.py` applique ce protocole à des juges fictifs
de qualité connue, et doit passer. Un bon juge est validé dans au moins 90 % des cas, un mauvais juge échoue
dans au moins 97 %, un humain irrégulier est arrêté par le plancher dans au moins 97 %, et un bon juge
soumis à des pannes partielles échoue dans au plus 8 %.

## 6. Modèle

- On appelle toujours l'identifiant daté du modèle, jamais un alias qui suit la dernière version.
- Chaque verdict enregistre : l'identifiant demandé, le nom de modèle renvoyé par l'API et l'empreinte
  SHA-256 du prompt.
- Le juge est d'une autre famille de modèle que tout candidat qu'il servira à évaluer comme cerveau du
  veilleur. Sinon, ce candidat est évalué uniquement sur les étiquettes humaines.
- Retrait annoncé du modèle, ou changement de la liste des géants : c'est un nouveau juge. Période de
  recouvrement (ancien et nouveau juge sur les mêmes news pendant quelques semaines avant le retrait), puis
  validation complète sur une nouvelle moitié jamais regardée.
- Un changement de la liste des géants coûterait donc un mois de validation. Avant le premier changement,
  une procédure allégée pour ce cas précis sera écrite et commitée, avant tout résultat du nouveau juge.

## 7. Entraînement

- Le juge n'évalue jamais un modèle entraîné sur ses propres verdicts : l'arbitre final reste l'humain.
- Les étiquettes humaines ne servent jamais à entraîner un modèle.
- Dès que les verdicts du juge entraînent un modèle, l'audit humain régulier continue : c'est lui qui
  détecterait un empoisonnement des données par une news piégée.

## 8. Modification

- Toute modification de ce fichier passe par un nouveau commit dont le message dit pourquoi, avant tout
  nouveau résultat.
- L'historique de la branche main n'est jamais réécrit (pas de force push).
- L'empreinte SHA-256 de chaque version de ce fichier est transmise au superviseur, qui sert de témoin
  extérieur daté.
