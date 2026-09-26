# Changements

## v8.2 (depuis la v8.1)

Les cinq points bloquants de la revue de la v8.1. Le fichier de tests du superviseur est intégré tel quel
(`tests/test_revue_v81.py`) : ses deux tests échouent sur la v8.1 (« FedRaises Rates », 15 % d'alertes dans le
tirage au lieu de 5 %) et passent sur la v8.2. La suite complète compte 113 tests.

1. Séance interrompue : une news déjà étiquetée tirée au hasard n'est plus marquée à la composition de la séance,
   mais quand la séance l'atteint. Une séance mélangée arrêtée n'importe où reste un échantillon au hasard.
   Une étiquette à revoir tirée au hasard est reposée puis marquée.
2. `nettoyer()` : les blancs invisibles (saut de ligne, tabulation, espace insécable) deviennent des espaces au
   lieu de coller les mots. `--reclasser` relit chez Alpaca les 7 derniers jours pour réparer les fiches stockées.
3. Plus de « p = passer » : règle du doute, « dans le doute, réponds n ».
4. Les étiquettes « aleatoire » de la v8 sont renommées « aleatoire_v8 » (migration unique, tracée dans la table
   `migrations`) et sortent du calcul des ratés.
5. Le guide cite des exemples que les règles ne détectent pas (guerre, faillite d'une grande banque, interdiction
   visant un géant, départ du patron d'un géant).

Deux points de la liste « pour plus tard », traités parce qu'ils étaient liés aux corrections :

- Une news relue est mise à jour en entier (texte, codes et classement), plus seulement son résumé et sa note.
- Une erreur du courtier pendant un ordre est tracée (ordre et journal), plus aucun ordre ne part pendant la
  réunion, et la veille tourne quand même.

Restent pour plus tard : les mots-clés manquants (« to acquire », « sues », « lays off », « CEO », « ban ») et
le risque de « sec » dans les résumés, à trancher avec la mesure.
