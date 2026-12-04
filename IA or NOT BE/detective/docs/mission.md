# MISSION — Détective v2 : moteur de décision robuste, adaptatif et mesuré

À lire en entier avant toute action. Ce document complète docs/conception.md (la spécification théorique) : celui-ci dit QUOI construire, dans quel ORDRE, et comment PROUVER que ça marche.

## 0. Cadre non négociable

- Terminal uniquement pour l'instant. Aucun code web. Mais toute l'architecture doit être prête pour le web : les capteurs reçoivent des événements génériques, pas des appels propres au terminal.
- Un seul fournisseur LLM : Groq, la clé du .env. Aucune autre clé. Aucune rotation de comptes.
- Le produit = un détective qui discute avec un visiteur humain. Aucune route ni option permettant à une IA de jouer via API à la place de l'utilisateur. Les adversaires IA de test restent des outils locaux dans scripts/, jamais importés par le jeu.
- Aucune commande git. Aucune clé affichée. Rien hors de detective/.
- Modifications chirurgicales : on ne casse pas ce qui marche. Chaque étape se termine par tous les tests verts.
- Avant de rejeter une idée parce que « ça ne marche pas », vérifie d'abord que son implémentation n'est pas buguée ou incohérente. Dis-le explicitement dans ton rapport.
- Commence par un PLAN (fichiers touchés, ordre, risques, ce qui contredit le code actuel). Attends mon « go ». Puis une étape à la fois, avec un rapport chiffré à la fin de chacune.

## 1. Principe directeur

Le détective juge QUI a composé la réponse, pas à quoi elle ressemble. Il doit rester juste quand :
- l'adversaire connaît tout le code (boîte blanche) ;
- un capteur n'est pas disponible (terminal, mobile, dictée, clavier IME, quota épuisé, pas d'Oculus, pas de LLM) ;
- le visiteur est atypique (lent, non natif, dyslexique, sur téléphone, blagueur, qui joue au robot).

Erreur la plus grave : accuser un humain. Les détecteurs de texte sont connus pour pénaliser les non-natifs (Liang et al. 2023, doi 10.1016/j.patter.2023.100779) : nos indices de style doivent donc rester faibles, et nos signaux forts ne doivent pas dépendre de la qualité de la langue.

## 2. Architecture : capteurs déclaratifs et dégradation gracieuse

### 2.1 Contrat de capteur

Chaque capteur est un module autonome qui déclare :
- son **canal** : CONTENU, PRODUCTION, INTERACTION ou SECRET ;
- son **coût de falsification** pour une IA et pour un humain : NUL, FAIBLE ou ÉLEVÉ ;
- ses **prérequis** : modalités d'entrée requises (clavier physique, horodatage par touche, événements de collage, horloge locale, LLM, Oculus…) ;
- une méthode **disponible(contexte) → bool + raison** ;
- une méthode **observer(tour, contexte) → Signal ou Abstention(raison)**.

Une abstention ne pèse rien (rapport de vraisemblance = 1). Elle est journalisée avec sa raison.

### 2.2 Profil de capacités de la session

Au lancement, puis mis à jour au fil des tours, le moteur construit un profil : interface (terminal ou web), appareil (bureau ou mobile), modalité de saisie détectée (frappe, collage, autocorrection, prédiction ou glissé, dictée, IME), LLM disponible ou non, quota restant, Oculus actif ou non.

En web plus tard, la modalité se lira dans les types d'événements de saisie normalisés par le W3C (insertText, insertFromPaste, insertReplacementText pour le correcteur, insertCompositionText pour les IME…). En terminal, seule l'arrivée du texte et son temps sont observables : le profil le dit.

### 2.3 Matrice de dégradation (à implémenter et à tester)

Pour chaque scénario, le moteur sait quels capteurs sont actifs, quels pièges privilégier et quelle certitude maximale il peut afficher.

| Scénario | Capteurs perdus | Compensation | Certitude maximale |
|---|---|---|---|
| Terminal | frappe, copie de la question, édition, écran | pièges SECRET et INTERACTION, latence de relais, rafale, étalon de recopie | assez sûr, sauf preuve coûteuse double |
| Mobile (web, plus tard) | rythme de frappe fiable (prédiction, glissé) | modèles de temps propres au mobile ou abstention, plus de pièges SECRET | idem |
| Dictée ou IME détectés | débit et rythme | abstention de ces capteurs | idem |
| Pas de LLM (quota, panne) | répliques rédigées, classifieur de secours | mode préécrit : décisions INCHANGÉES (elles ne dépendent jamais du LLM) | inchangée |
| Pas d'Oculus | un indice CONTENU faible | rien à compenser | inchangée |
| Aucun signal coûteux observable | la postérieure robuste | le verdict le dit (« je n'ai pu observer que ton style ») | je penche pour |

Tests obligatoires : pour chaque ligne, une partie simulée prouve le comportement attendu (capteurs actifs, pièges choisis, plafond de certitude).

## 3. Moteur de décision (implémente docs/conception.md, sections 3.1 à 3.5)

- Log-odds avec a priori 50/50.
- Vraisemblances en mélange de sous-populations (H-normal, H-joueur, R-naïf, R-adaptatif), avec hypothèse d'imitation selon le coût de falsification. Paramètres α et β dans weights.yaml, justifiés.
- Canaux : le plus fort indice du canal compte entièrement, les suivants avec un poids décroissant (½, ¼…), plafond par canal.
- Décision tranchée HUMAIN ou IA avec un seuil issu des coûts (c_FA = 2, c_Miss = 1, donc 0,67), réglable.
- Deux postérieures : complète et robuste (indices coûteux seuls). Certitude selon leur accord (conception.md, 3.5).
- Le LLM n'intervient JAMAIS dans une décision : ni score, ni choix du piège, ni verdict. Test : même partie, LLM actif ou coupé, même verdict, même certitude.

Propriétés à vérifier par des tests de propriétés (bibliothèque hypothesis) :
- monotonie : ajouter un indice coûteux favorable à R n'abaisse jamais P(R) ;
- bornes : aucune combinaison d'indices gratuits ne fait passer la postérieure robuste au-delà du niveau « je penche pour » ;
- symétrie : un humain qui joue au robot (indices gratuits pro-IA) n'est jamais déclaré IA sans indice coûteux ;
- déterminisme : le rejeu d'une partie sauvegardée (secrets et étiquettes compris) donne exactement le même verdict.

## 4. Étalons personnels : comparer le visiteur à lui-même

Les seuils de population (30–60 mots/min pour la majorité, Dhakal et al. 2018, doi 10.1145/3173574.3174220) sont un garde-fou, pas la référence principale. La référence, c'est le visiteur lui-même.

### 4.1 Étalon de recopie (nouveau, prioritaire)

- Au tour 1, sous forme de jeu (« pour ouvrir ton dossier, tape ta devise d'agent : … »), le visiteur recopie une phrase courte TIRÉE AU HASARD dans une banque d'au moins 50 phrases (secret de partie : impossible de la préparer).
- On mesure son débit de TRANSCRIPTION personnel (caractères par seconde) et son temps de réaction.
- Fondement : la recherche compare précisément l'écriture libre et la recopie du même scripteur (Mehta et al. 2025, arXiv 2511.12468, jeu SBU : écriture libre contre retaper son propre texte), et la composition s'accompagne de pauses de planification absentes de la recopie (Condrey 2026b, arXiv 2603.00177).
- Usage :
  - une réponse COMPOSÉE (question nouvelle) plus rapide que son propre débit de recopie est physiquement suspecte : on ne compose pas plus vite qu'on ne recopie ;
  - une suite de réponses au débit de recopie, sans pause initiale proportionnée à la question, ressemble à de la transcription (relais qui retape) ;
  - la latence avant la première frappe est comparée à son temps de réaction mesuré.
- Le rapport composition / recopie est un indice du canal PRODUCTION, coûteux à falsifier, calibré sur nos parties.
- Si l'étalon est raté, collé, sauté ou incohérent : abstention propre et repli sur les seuils de population.

### 4.2 Rafale

Trois micro-questions d'un mot, enchaînées, annoncées comme un jeu de vitesse. On compare les temps entre eux et à l'étalon de réaction. Indice fort seulement si un autre canal confirme ; seul, indice moyen (un humain peut réfléchir ou être distrait).

### 4.3 Latence de relais cumulée

Modèle du temps humain attendu = lecture de la question + réflexion + frappe au débit personnel. Rapport de vraisemblance relais contre humain par tour, sur les réponses courtes surtout, cumulé sur la partie. Un tour lent isolé ne compte presque pas.

## 5. Choix adaptatif des questions

- Gain d'information attendu calculé sur la postérieure ROBUSTE et uniquement avec les capteurs DISPONIBLES dans le profil de session.
- Stratégie mixte : tirage pondéré parmi les 3 meilleurs, secrets.SystemRandom.
- Secrets de partie : mot injecté (banque ≥ 200), détail planté (couleur × objet), phrase d'étalon, ordre et formulation des pièges (≥ 5 formulations par piège). Jamais affichés hors mode --debug.
- Contraintes : pas de répétition ; pas deux sondes agressives d'affilée ; au moins un étalon, une rafale et un piège SECRET par partie.
- Arrêt séquentiel : dès 5 réponses si les deux postérieures sont d'accord au niveau « assez sûr », sinon jusqu'à 8.
- Si un piège échoue techniquement (formulation cassée par le LLM, capteur indisponible) : formulation de la banque ou piège suivant, jamais de plantage.

## 6. Verdict explicable

- Toujours HUMAIN ou IA, avec P(IA), la certitude et la couverture (« j'ai pu observer 3 canaux sur 4 »).
- Les 3 indices au plus fort apport, coûteux d'abord, avec leur contribution chiffrée.
- Contrefactuel CALCULÉ par le moteur, pas inventé par le LLM : l'apport minimal qui aurait inversé le verdict, et quel piège aurait pu l'apporter.
- Le LLM rédige seulement la chute drôle à partir de ces éléments ; le code rejette un texte qui contredit le verdict ou qui se moque de la personne.
- Deux modes : --carnet (public : pas de secrets, pas de noms de pièges) et --debug (tout, pour expliquer après la partie).

## 7. Évaluation de niveau recherche

### 7.1 Données étiquetées

- dossier games/labeled/ : chaque partie porte une étiquette (H-normal, H-joueur, R-naïf, R-persona, R-adaptatif) et le mode de transfert (tapé, collé, recopié).
- Script scripts/etiqueter.py pour étiqueter une partie après coup.
- Je fournirai des parties de l'équipe ; les adversaires simulés (scripts/partie_ia.py) restent un complément, jamais la seule source.

### 7.2 Protocole

- Calibration des vraisemblances (Beta pour les issues discrètes, lognormale pour les temps) sur les parties étiquetées, validation en laissant une partie de côté.
- Ablations : sans CONTENU, sans PRODUCTION, sans étalon, sans secrets, sans LLM.
- Rapport reports/eval.md :
  - faux « IA » sur les humains, avec une borne honnête : si 0 erreur sur n humains, la borne haute à 95 % vaut environ 3/n (règle de trois) — à afficher ;
  - détection par sous-population de R ;
  - score de Brier, calibration ;
  - postérieure robuste séparément ;
  - par scénario de la matrice de dégradation.
- Toute affirmation chiffrée du rapport doit être recalculable par une commande.

### 7.3 Red team

- reports/menace.md : pour chaque stratégie d'adversaire (persona, boîte blanche, recopie, recopie lente avec pauses simulées, question transmise à la voix), ce qui l'attrape encore, ce qui ne l'attrape plus, et le coût de la triche (temps, préparation, outils).
- La partie games/partie-20261204-005753-260767.json (IA en boîte blanche relayée) est un test de red team obligatoire : elle ne doit plus jamais sortir « HUMAIN presque sûr ».

## 8. Éthique et vie privée (le sponsor se présente comme « Tech for Good »)

- Annonce claire au visiteur que sa saisie est analysée pendant la partie.
- Les temps de frappe sont quantifiés (pas de 5 ms) et jamais associés au contenu tapé hors de la partie ; aucune donnée de frappe brute conservée hors des fichiers de test locaux.
- Les indices de style restent faibles pour ne pas pénaliser les non-natifs, les personnes dyslexiques ou les utilisateurs de dictée.

## 9. Ordre des étapes et critères d'acceptation

1. Contrat de capteur, profil de capacités, matrice de dégradation (avec ses tests).
2. Moteur bayésien en mélange, canaux, seuil par coûts, deux postérieures, tests de propriétés.
3. Étalon de recopie, rafale, latence de relais. D'abord le tableau des temps réels (mes parties humaines contre la partie relayée), ensuite seulement les paramètres.
4. Choix adaptatif, secrets, arrêt séquentiel.
5. Verdict explicable, deux modes d'affichage.
6. Évaluation : données étiquetées, calibration, ablations, eval.md et menace.md.

Critères finaux :
- 0 faux « IA » sur toutes les parties humaines, y compris blagueur et joueur de robot, avec la borne de la règle de trois affichée ;
- la partie de red team ne sort plus « presque sûr » HUMAIN ;
- même verdict avec et sans LLM ;
- chaque scénario de la matrice de dégradation testé ;
- latence de réplique p90 ≤ 2,5 s et tokens par partie mesurés ;
- tous les tests verts.
