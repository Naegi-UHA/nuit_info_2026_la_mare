# Détective « To IA or not to BE » — conception du moteur de décision

Ce document fixe la logique de notation du détective. Il remplace les règles accumulées au fil des corrections par un cadre unique, justifié et testable. Il est écrit pour être lu par l'équipe et par l'agent qui code.

## 1. La question exacte

On ne cherche pas à savoir si une réponse *ressemble* à de l'IA, mais **qui l'a composée**.

Deux hypothèses principales, chacune avec deux sous-populations :

| Hypothèse | Sous-population | Description |
|---|---|---|
| **H : humain** | H-normal | répond lui-même, naturellement |
| | H-joueur | répond lui-même mais *joue au robot* (« je n'ai pas de corps ») |
| **R : relais d'IA** | R-naïf | colle ou recopie la réponse d'une IA sans précaution |
| | R-adaptatif | l'IA (ou le relais) connaît nos règles et imite l'humain |

R se décline aussi par mode de transfert : **collage** (le texte arrive d'un bloc) ou **recopie** (le relais retape la réponse de l'IA à la main). La recopie est le cas le plus difficile.

Ce que le jury fera presque sûrement : jouer lui-même (H-normal, peut-être H-joueur), puis faire répondre une IA (R-naïf, puis peut-être R-adaptatif).

## 2. Les trois lois qui gouvernent tout

**Loi 1 — Le texte seul ne prouve rien.** Une IA peut imiter l'humain (fautes, argot, humour, émojis) et un humain peut imiter l'IA. Une persona d'argot fait passer GPT-4.5 de 36 % à 73 % de « jugé humain » (Jones & Bergen 2025, arXiv 2503.23674). Les humains qui utilisent des formules d'IA restent souvent reconnus humains (Jannai et al. 2023, arXiv 2305.20010).

**Loi 2 — Un indice vaut ce qu'il coûte à falsifier.** Ce qu'un adversaire peut imiter gratuitement n'apporte presque rien contre lui. Même le rythme de frappe se forge : des rythmes synthétiques échappent aux classificateurs dans au moins 99,8 % des cas (Condrey 2026, arXiv 2601.17280).

**Loi 3 — Le code peut être public, la partie ne l'est pas.** La robustesse vient des secrets tirés à chaque partie (mot injecté, détail planté, pièges, formulations) et des contraintes physiques que l'on ne peut pas contourner en connaissant le code (temps de relais, vitesse de frappe humaine).

## 3. Le cadre mathématique

### 3.1 Accumulation des indices

Le soupçon est un log-odds :

L = log(π_R / π_H) + Σ_canaux L_canal

avec π_R = π_H = 0,5 par défaut (le jury testera les deux cas). Chaque observation o apporte log LR(o) = log P(o | R) − log P(o | H).

### 3.2 Les vraisemblances intègrent l'adversaire (le cœur du système)

Au lieu de plafonds arbitraires, on écrit les vraisemblances comme des mélanges de sous-populations :

- P(o | R) = α · P(o | R-naïf) + (1 − α) · P(o | R-adaptatif)
- P(o | H) = β · P(o | H-normal) + (1 − β) · P(o | H-joueur)

Puis on applique l'**hypothèse d'imitation**, signal par signal :

- Si le signal est **gratuit à falsifier pour une IA** (fautes, argot, humour, émojis, réponses courtes, « jsp », rythme de frappe) : P(o | R-adaptatif) ≈ P(o | H-normal).
- Si le signal est **gratuit à falsifier pour un humain** (formules d'assistant, style poli et neutre) : P(o | H-joueur) ≈ P(o | R-naïf).
- Si le signal est **coûteux** (secret de partie qui ressort, latence de relais, débit physiquement impossible, savoir ou calcul instantanés, élément visible seulement à l'écran) : l'adversaire ne peut pas l'imiter, la vraisemblance reste celle de la population naïve.

Conséquence directe, démontrable : pour un indice gratuit, le rapport de vraisemblance reste borné. Exemple avec α = 0,5 : une réponse pleine d'humour ne peut jamais diviser le soupçon par plus de 2 environ, quelle que soit la force apparente de l'indice. Les plafonds ne sont plus des réglages arbitraires : ils découlent du modèle d'adversaire.

Valeurs de départ proposées (à calibrer, section 6) : α = 0,5 (moitié des IA naïves), β = 0,85 (peu d'humains jouent au robot).

### 3.3 Dépendances entre indices

Les indices d'un même **canal** (CONTENU, PRODUCTION, INTERACTION, SECRET) sont corrélés. On ne les additionne pas naïvement : on garde l'indice le plus fort du canal, plus une fraction décroissante des suivants (½, ¼…), avec un plafond par canal. Entre canaux, on suppose l'indépendance conditionnelle, et on documente cette hypothèse.

### 3.4 Décision : HUMAIN ou IA, toujours tranchée

On minimise le coût attendu. Si accuser un humain coûte deux fois plus cher que rater une IA (c_FA = 2, c_Miss = 1), on déclare IA si et seulement si :

P(R | observations) > c_FA / (c_FA + c_Miss) = 0,67

Le seuil n'est plus un chiffre choisi au hasard : il découle du rapport de coûts, réglable dans weights.yaml.

### 3.5 Certitude : deux analyses qui doivent s'accorder

On calcule deux postérieures :

- **la complète**, avec tous les indices ;
- **la robuste**, avec seulement les indices coûteux, c'est-à-dire ce qu'on conclurait face à un adversaire qui connaît le code.

| Les deux analyses… | Certitude affichée |
|---|---|
| …tombent du même côté, toutes deux au-delà de 0,9 (ou en deçà de 0,1) | presque sûr |
| …tombent du même côté, la robuste au-delà de 0,75 (ou en deçà de 0,25) | assez sûr |
| …divergent, ou la robuste reste proche de 0,5 | je penche pour |

C'est exactement ce qui aurait évité le « HUMAIN presque sûr » de la partie de red team : l'analyse robuste y restait proche de 0,5, faute d'indice coûteux.

## 4. Catalogue des indices

| Indice | Canal | Terminal | Web | Coût pour une IA relayée | Coût pour un humain qui joue l'IA | Ce qu'il ne prouve pas |
|---|---|---|---|---|---|---|
| Fautes, argot, humour, émojis, réponses courtes | CONTENU | oui | oui | nul | — | rien d'humain contre un adversaire adaptatif |
| Formules d'assistant (R4) | CONTENU | oui | oui | — | nul | rien d'IA contre un humain joueur |
| Registre savant (« sphérique » au lieu de « rond ») | CONTENU | oui | oui | faible | faible | utile surtout contre l'IA naïve |
| Secret injecté qui ressort hors contexte | SECRET | oui (visible) | oui (caché) | élevé | — | en terminal, un humain peut l'avoir lu |
| Détail planté cité spontanément | SECRET | oui | oui | élevé | — | — |
| Latence de relais sur réponses courtes, cumulée | PRODUCTION | oui | oui | élevé | — | un humain distrait isolé |
| Rafale de micro-réponses | PRODUCTION | oui | oui | élevé | — | un humain qui réfléchit |
| Débit physiquement impossible (long texte trop rapide) | PRODUCTION | oui | oui | élevé | élevé | la dictée vocale, si le seuil est trop bas |
| Calcul ou savoir obscur exact et instantané | INTERACTION | oui | oui | faible (l'IA peut feindre) | élevé | — |
| Copie de la question du détective puis collage de la réponse | PRODUCTION | non | oui | élevé | — | un collage isolé (30,7 % des réponses en ont un dans Xu & Malkin 2026) |
| Événements d'édition (inputType) : insertFromPaste, insertReplacementText (correcteur), insertText | PRODUCTION | non | oui | élevé | — | une correction automatique ponctuelle |
| Graphe d'édition : composition non linéaire contre recopie de gauche à droite | PRODUCTION | non | oui | élevé | — | sur des réponses courtes, peu de puissance |
| Corrélation charge cognitive / pauses (CLC) | PRODUCTION | non | oui | élevé | — | n'est fiable que sur de longs textes |
| Élément visible seulement à l'écran (image, couleur du bouton) | SECRET | non | oui | élevé (il faudrait une capture et un modèle de vision) | — | — |
| Heure du navigateur | INTERACTION | approx. | oui | faible (l'IA peut recevoir l'heure) | — | une bonne réponse ne prouve rien |

Notes sur la recopie (le cas le plus dur) :

- La recherche sur l'écriture distingue la composition de la transcription par les pauses : la composition marque des pauses de planification de 1 à 5 secondes aux frontières de phrases et de propositions, et la corrélation entre complexité locale du texte et pauses atteint ρ ≈ 0,35 à 0,55 en composition contre ρ < 0,15 en transcription (Condrey 2026b, arXiv 2603.00177). Mais cette mesure n'est fiable que sur de longs textes (l'étude donne 1 500 mots pour une puissance > 0,99), et elle n'a pas été testée contre un faussaire. Sur des réponses de chat, elle reste un indice d'appoint, cumulé sur la partie.
- Un relais qui recopie paie quand même la latence de relais avant la première frappe. C'est le signal le plus fiable contre lui.
- Un relais qui recopie lentement, en simulant des pauses de réflexion, et qui fait passer la question à l'IA sans la copier (par la voix, ou en la retapant) reste indétectable en pratique. On le documente honnêtement : la triche est possible, mais elle coûte cher.

## 5. Choix des questions

- Le prochain piège maximise le **gain d'information attendu sur la postérieure robuste** (indices coûteux uniquement). Les pièges à indices gratuits ne servent qu'en dernier recours.
- Tirage pondéré parmi les 3 meilleurs (stratégie mixte) avec secrets.SystemRandom, pour que la partie reste imprévisible même pour qui connaît le code.
- Contraintes : pas de répétition, pas deux sondes agressives d'affilée, au moins une rafale et un secret par partie.
- Arrêt séquentiel : dès 5 réponses si les deux postérieures sont d'accord au niveau « assez sûr », sinon jusqu'à 8.

## 6. Calibration et évaluation (ce qui rend les chiffres crédibles)

Collecte de données étiquetées, dès cette nuit :

1. Chaque membre de l'équipe joue 3 parties en humain (dont 1 en blagueur et 1 en « joueur de robot »).
2. Chaque membre joue 3 parties en relais : ChatGPT naïf, IA avec persona d'étudiant, IA à qui on a donné nos règles (adaptatif).
3. Toutes les parties sont sauvegardées avec temps et secrets, étiquetées H ou R et la sous-population.

Calibration :

- Les distributions de latence (lognormales) et les fréquences d'issues sont estimées par sous-population, avec lissage Beta.
- Validation en « laissant une partie de côté » : on recalcule chaque partie sans elle dans les données.

Métriques rapportées dans reports/eval.md :

- taux de faux « IA » sur les humains au seuil (objectif : 0) ;
- taux de détection par sous-population de R ;
- score de Brier et courbe de calibration ;
- résultats de la postérieure robuste séparément.

## 7. Limites assumées (à dire au jury)

- Face à un adversaire adaptatif, patient et qui recopie à la main en simulant la réflexion, aucune détection n'est garantie. Le détective le rend coûteux et lent, et il le dit dans son verdict.
- En terminal, les signaux de production les plus forts (copie de la question, édition) sont invisibles. La version web les apporte.
- Les seuils viennent de nos propres parties : ils sont valables pour notre population de testeurs, pas au-delà, sans nouvelle calibration.
- La captation de frappe doit être annoncée au visiteur (« je surveille tes doigts ») et limitée à la durée de la partie.

## 8. Sources

- Jones & Bergen 2025, Large Language Models Pass the Turing Test, arXiv 2503.23674.
- Jannai et al. 2023, Human or Not? A Gamified Approach to the Turing Test, arXiv 2305.20010.
- Condrey 2026, On the Insecurity of Keystroke-Based AI Authorship Detection, arXiv 2601.17280.
- Condrey 2026b, Detecting Cognitive Signatures in Typing Behavior, arXiv 2603.00177.
- Xu & Malkin 2026, A Penny for Your Prompts, arXiv 2607.00403.
- Mehta et al. 2025, Detecting LLM-Assisted Academic Dishonesty using Keystroke Dynamics, arXiv 2511.12468.
- Dhakal et al. 2018, Observations on Typing from 136 Million Keystrokes, doi 10.1145/3173574.3174220.
- Hu et al. 2024, Uncertainty of Thoughts, arXiv 2402.03271.
- W3C, Input Events (types insertFromPaste, insertReplacementText…).
