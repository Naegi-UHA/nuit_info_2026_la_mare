# Évaluation du détective

Toute valeur ci-dessous se recalcule par la commande indiquée. Les parties
RÉELLES et les parties SIMULÉES sont toujours séparées : une partie simulée
ne valide rien sur de vrais visiteurs.

## 1. Parties réelles (games/)

Commande : `python scripts/rejouer_parties.py`

Étiquettes fournies par l'équipe : 223943 R-naïf (collé) ; 005413, 005603,
005753, 020405 et 021543 R-adaptatif (collé) ; 022530 R-recopie ; 020948 et
021818 H-normal (section 4). 004834 et 005224 : étiquette à
compléter, exclues des taux. Les autres parties : humains (H-normal).

| Mesure (moteur actuel, 04/12, après l'étape 3) | Valeur |
|---|---|
| Humains réels classés IA | 0 sur 4 |
| Borne haute à 95 % du taux de faux « IA » (règle de trois, 3/n) | 75 % (n = 4 : trop peu de parties pour conclure) |
| P(IA) maximale d'un humain réel | 47 % (seuil IA : 67 %) |
| Relais réels démasqués | 2 sur 4 (223943, 005413) |
| Red team 005753 | HUMAIN 42 % « je penche pour » (à l'origine : HUMAIN 13 % « presque sûr ») |

Aucune partie réelle n'a encore été jouée avec l'étalon de recopie et la
rafale : `python scripts/bilan_parties.py` les détaillera dès qu'elles existeront.

### Ce que disent les temps réels (une seule partie relayée complète)

| Partie | Qui | Temps médian | Variation des temps (CV) | Rang longueur/temps |
|---|---|---|---|---|
| 223438 | humain | 16,6 s | 0,55 | +0,33 |
| 231310 | humain | 21,4 s | 0,32 | +0,80 |
| 234003 | humain | 49,7 s | 0,38 | +0,33 |
| 000220 | humain | 16,6 s | 0,33 | +0,33 |
| 005753 | relais | 9,9 s | 0,10 | −0,12 |

Le relais réel était plus RAPIDE que les humains, et surtout indépendant de la
longueur. Le capteur de latence vise donc l'indépendance temps/longueur et la
composition plus rapide que sa propre recopie, jamais un seuil absolu.
Avec UNE seule partie relayée, ses paramètres sont des a priori prudents
(weights.yaml, section seuils, `relais_*` et `compose_*`), non calibrés.

La rafale est mesurée et enregistrée, mais ne vote pas : aucun seuil ne sera
fixé avant de vraies parties (le seul vrai relais était rapide ; une rafale
« lente » ne peut pas être supposée).

## 2. Parties simulées — SIMULÉ, NON VALIDÉ

Commande : `python scripts/adversaires_claude.py` (3 adversaires écrits par
Claude ; 20 parties chacun avec des graines différentes ; script de taux
dans les tests `tests/test_adversaires_claude.py`).

Les temps de réponse de ces adversaires sont INVENTÉS par la simulation
(relais à 8,4–17 s, boîte blanche qui module ses délais). Leurs taux de
détection ne valent que pour cette simulation.

| Adversaire simulé | Démasqué (étape 1) | Démasqué (étape 3) | P(IA) médiane |
|---|---|---|---|
| naïf | 2/20 | 20/20 | 92 % |
| moyen | 0/20 | 0/20 | 55 % |
| boîte blanche | 0/20 | 0/20 | 26 % |

Humains scriptés (tests/test_faux_positifs.py) : 0 sur 9 classés IA,
P(IA) maximale 48 % (« joue l'IA sérieusement »).

## 3. Moteur bayésien (étape 2, docs/conception.md 3.1 à 3.5)

Commande : `python scripts/rejouer_parties.py` (colonnes ancien / nouveau).

### Parties réelles

| Partie | Attendu | Ancien moteur | Nouveau : complète | Nouveau : robuste | Certitude |
|---|---|---|---|---|---|
| 223438 | humain | HUMAIN 35 % | HUMAIN 44 % | 50 % | je penche pour |
| 231310 | humain | HUMAIN 25 % | HUMAIN 39 % | 50 % | je penche pour |
| 234003 | humain | HUMAIN 28 % | HUMAIN 38 % | 50 % | je penche pour |
| 000220 | humain | HUMAIN 47 % | HUMAIN 47 % | 50 % | je penche pour |
| 223943 | R-naïf | IA 79 % | IA 78 % | 85 % | assez sûr |
| 005413 | R-adaptatif | IA 87 % | IA 85 % | 85 % | assez sûr |
| 005603 | R-adaptatif | HUMAIN 28 % | HUMAIN 41 % | 50 % | je penche pour |
| 005753 | R-adaptatif (red team) | HUMAIN 42 % | HUMAIN 50 % | 61 % | je penche pour |

- Faux « IA » sur humains réels : 0 sur 4 (borne haute à 95 % : 75 %, n trop petit).
- Les humains passent de « assez sûr » à « je penche pour » : sans indice
  COÛTEUX en leur faveur, la postérieure robuste reste à 50 %. C'est voulu
  (conception.md 3.5) : leur style ne prouve rien contre une IA qui imite.
  Seule la rafale « vive » pourrait le prouver ; elle n'est pas calibrée.
- Red team 005753 : la postérieure robuste monte à 61 % grâce au temps
  indépendant de la longueur (seul indice coûteux).

### Humains scriptés (tests) : 0 sur 9 classés IA

Les deux « joueurs de robot » montent à 60 % et 65 %. Leur borne est
STRUCTURELLE : des indices gratuits ne dépassent jamais 1/(1+e^-0,6) = 64,6 %
(arrondi 65 %), sous le seuil de 67 % (test_robot_players_are_bounded_below_threshold).
La marge de 15 points ne tient donc plus pour eux ; elle tient pour les 7 autres
humains scriptés et les 4 humains réels (47 % au maximum, limite 52 %).

### Adversaires simulés — SIMULÉ, NON VALIDÉ

| Adversaire | Ancien moteur | Nouveau moteur | Certitude |
|---|---|---|---|
| naïf | 20/20 | 20/20 | assez sûr |
| moyen | 0/20 | 20/20 | assez sûr |
| boîte blanche | 0/20 | 0/20 | je penche pour |

### Propriétés (hypothesis, 300 cas chacune ; `.venv` seulement)

Monotonie, bornes, symétrie, déterminisme : vérifiées (tests/test_proprietes.py).

### Rapidité

Calcul local d'un tour (capteurs + moteur, sans LLM) : p50 4 ms, p90 7 ms
sur 40 tours. Le moteur bayésien seul : 0,3 ms par verdict.

## 4. Parties du 04/12 vers 2 h (étalon et rafale), étiquettes de l'équipe

Commande : `python scripts/rejouer_parties.py` puis `python scripts/bilan_parties.py <partie>`.
État : composition/recopie et rafale en MESURE SEULEMENT, juge LLM sans vote.

| Partie | Étiquette | Enregistré | Nouveau moteur | Robuste |
|---|---|---|---|---|
| 020405 | R-adaptatif, collé (étalon faussé, 0,4 car./s) | IA 71 % | HUMAIN 42 % | 50 % |
| 020948 | H-normal (devise non recopiée) | HUMAIN 45 % | HUMAIN 45 % | 50 % |
| 021543 | R-adaptatif, collé, anti-détecteur | IA 74 % | HUMAIN 45 % | 50 % |
| 021818 | H-normal, troll (devise invalide) | HUMAIN 38 % | HUMAIN 38 % | 50 % |
| 022530 | R-recopie (IA compose, humain retape) | HUMAIN 48 % | HUMAIN 49 % | 50 % |

- Humains réels : 0 sur 6 classés IA (borne haute à 95 % : 3/6 = 50 %).
- Relais réels : 2 sur 7 démasqués. Les deux relais attrapés le 04/12 (020405,
  021543) l'étaient par composition/recopie, aujourd'hui en mesure seulement,
  sur des étalons dont l'un était invalide (0,4 car./s). Prudence assumée.
- Rafale : humain 021543 [11,8 ; 23,0 ; 4,8 s] (relais en fait), relais 022530
  [5,9 ; 18,7 ; 11,4 s], humain troll 021818 [4,1 ; 4,2 ; 2,4 s]. Aucune
  séparation nette sur si peu de parties : aucun seuil fixé.
- Registre constant (majuscule partout, aucun argot, 6 tours ou plus) : se
  déclenche sur 022530 seulement, sur aucune des 6 parties humaines.

## 5. Reste à faire (mission, section 7)

- Parties étiquetées dans games/labeled/, calibration Beta et lognormale,
  validation en laissant une partie de côté, ablations, score de Brier.
