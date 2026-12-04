# nuit_info_2026_la_mare
Projet pour la nuit de l'info édition 2026 du groupe "La Mare".

## Labyrinthe Givré

Jeu de labyrinthe en pixel art (défi Lasergame Evolution). Thème : glacial, musée, pingouins, inventions loufoques.

- **Page du jeu** : `labyrinthe.html` (accessible depuis la porte « Labyrinthe » de l'accueil)
- **Code** : `js/labyrinthe.js`, `css/labyrinthe.css` — aucune dépendance, tout est dessiné sur un `<canvas>` et les sons/musiques sont synthétisés en direct (Web Audio), donc libres de droits.
- **Mode en ligne** : `js/labyrinthe-online.js` — charge [PeerJS](https://peerjs.com/) (depuis cdnjs) uniquement quand on joue en ligne.

### Lancer une partie

1. Ouvrir `labyrinthe.html`, choisir **Solo** ou **Duo**, entrer un pseudo, cliquer sur **Jouer**.
2. Le bouton **Aide** du menu explique les règles.

En local, servir le dossier (ex. `python3 -m http.server`) puis ouvrir `http://localhost:8000/labyrinthe.html`.

### Règles

- Un pingouin est enfermé la nuit dans un musée gelé : un grand labyrinthe généré aléatoirement à chaque partie.
- Des **portes** apparaissent au fur et à mesure dans les zones où le joueur peut aller (entre 6 et 20 pas de lui, hors de son champ de vision). Chacune rapporte **0, 1 ou 2 points (1 en moyenne)** et déclenche un effet tiré au moment où on la franchit.
- Une des portes est **la sortie** : elle termine la partie (+3 points). Aucune sortie avant 35 s, puis sa probabilité augmente jusqu'à 60 % par nouvelle porte (jauge **SORTIE** en haut à droite). À 5 min le musée ferme et **toutes** les portes deviennent la sortie ; à 6 min le gardien termine la partie.
- Les **Frigo-Trons** (robots-frigos gardiens) gèlent le pingouin 1,5 s et retirent 1 point.

Effets possibles derrière une porte (un message signale la fin de chaque effet) :

| Porte | Effet | Durée |
|---|---|---|
| Inverseur Polaire | commandes inversées | 10 s |
| Téléporteur à harengs | téléportation 14 à 45 pas plus loin | — |
| Gramophone farceur | son surprenant (coin coin, meuh, atchoum…) puis pas qui couinent | 12 s |
| Combinaison anti-gel | immortalité : toucher un Frigo-Tron fait BONK et rapporte +1 | 12 s |
| Lunettes embuées | champ de vision réduit (~2 cases) | 12 s |
| Lampe frontale 3000 | champ de vision augmenté (~9 cases) | 14 s |
| Négatoscope polaire | couleurs inversées | 10 s |
| Quête du conservateur | retrouver un objet perdu (flèche jaune autour du pingouin) : +3 | 45 s |
| Mini-jeu « pêche au hareng » | appuyer sur une flèche quand le curseur est dans le vert : +2 | 7 s |
| Mini-jeu « danse du pingouin » | mémoriser 4 flèches puis les rejouer : +3 | 7 s |
| Atelier des tirs | les boules de neige changent : **Triplex** (3 boules en éventail), **Rebondix** (ricochent jusqu'à 3 fois), **Méga-Boule 3000** (casse un mur fissuré d'un seul tir, sonne les robots 6 s) ou **Canon Rétro** (tire derrière soi) | 15 s |
| Porte en carton | rien | — |
| Sortie | fin de la partie, +3 | — |

**Boules de neige et murs fissurés** : Espace lance une boule de neige dans la direction du dernier pas (viseur jaune). Les murs **fissurés** cèdent au 2ᵉ tir et ouvrent un raccourci ; quelques fissures sont des trompe-l'œil qui ne cassent jamais (« TONK », du temps perdu). Une boule sonne un Frigo-Tron 3 s ; en duo, elle gèle l'autre joueur 0,7 s.

**Commandes** : ZQSD / WASD ou flèches + Espace pour tirer (solo) ; en duo J1 = ZQSD/WASD + Espace, J2 = flèches + Entrée. Échap = pause, M = son. Croix directionnelle avec bouton TIR à l'écran sur mobile.

**Duo (local)** : écran partagé, même labyrinthe et mêmes portes. La partie s'arrête dès que l'un des deux trouve la sortie ; le meilleur score gagne (en cas d'égalité, celui qui a trouvé la sortie).

**En ligne** (sans compte) : le bouton **En ligne** du menu crée un salon et affiche un lien (`labyrinthe.html#salon=CODE`) à envoyer. La personne qui l'ouvre choisit :

- **Jouer** : elle devient J2, chacun sur son propre écran (le premier invité qui choisit « Jouer » prend la place, les suivants regardent) ;
- **Regarder** : spectateur, on suit l'hôte (Tab, Espace ou clic pour passer d'un joueur à l'autre). On peut arriver en cours de partie.

Les navigateurs se connectent directement entre eux (WebRTC) ; le serveur public gratuit de PeerJS sert seulement à les mettre en relation. L'appareil de l'hôte fait tourner la partie et envoie l'état aux invités ~30 fois par seconde : il doit garder la page ouverte. En ligne, la pause ne stoppe pas le jeu ; seul l'hôte peut relancer ou arrêter la partie. Chaque appareil enregistre dans son classement uniquement son propre joueur.

**Classement** : enregistré sur l'appareil, séparé en Solo et Duo, avec le meilleur résultat de chaque pseudo. On peut le trier par points, portes franchies, temps (parties où la sortie a été trouvée), secrets découverts ou murs cassés.

### Actions et séquences cachées

| Secret | Comment le déclencher | Récompense |
|---|---|---|
| Pingouin quantique | 2 portes « téléportation » d'affilée | +3 points |
| Moins par moins = plus | tomber sur « commandes inversées » alors qu'elles sont déjà inversées | commandes rétablies, +2 points |
| Orchestre de la banquise | 3 portes « sons surprenants » d'affilée | tous les Frigo-Trons s'endorment 8 s |
| La sortie scintille | la vraie sortie lance une petite étincelle blanche toutes les ~3 s | on peut l'éviter pour continuer à marquer… ou foncer dessus |
| Pingouin doré | code Konami sur le menu : ↑ ↑ ↓ ↓ ← → ← → B A | apparence dorée pour J1 (refaire le code pour l'enlever) |
| Bonk | toucher un Frigo-Tron en étant immortel | +1 point |
| Code PINGOUIN (ou PINGUIN) | taper le mot au clavier pendant la partie | une armée de 12 pingouins apparaît autour de chaque joueur pendant 20 s et assomme les Frigo-Trons |
| Code FRIGO | taper le mot pendant la partie | les Frigo-Trons s'endorment 10 s |
| Code NUIT | taper le mot pendant la partie | vision augmentée 20 s pour tout le monde |

Chaque code ne marche qu'une fois par partie et compte comme un secret trouvé.
