# To IA or not to BE — le détective

Un détective interroge le visiteur (5 à 8 réponses) et tranche : a-t-il répondu
lui-même (HUMAIN) ou relayé une IA (IA) ? Le verdict donne toujours P(IA) et une
certitude (« presque sûr », « assez sûr », « je penche pour »).

> **Principe directeur.** Accuser un humain est l'erreur la plus grave. Le texte
> seul ne prouve rien : une IA imite l'humain, un humain imite l'IA. Seuls les
> indices **coûteux à falsifier** (temps de relais, secrets de partie, débit
> impossible, trace de collage) peuvent faire dire « IA ».
> Spécification : [`docs/conception.md`](docs/conception.md) (le moteur) et
> [`docs/mission.md`](docs/mission.md) (le plan, les critères).

## Installer et jouer

L'environnement officiel est `.venv`, à la racine du dépôt (Python 3.12).

```powershell
..\..\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Renseigne la clé dans `.env` (`GROQ_API_KEY`, ordre des modèles dans
`LLM_PROVIDERS`), puis :

```powershell
python -m backend.cli            # partie
python -m backend.cli --carnet   # partie + pistes, pièges, jetons consommés
```

Déroulé : devise d'agent à recopier (étalon de recopie, chronomètre lancé
après lecture), questions-pièges choisies par le code, rafale de trois mots
après la 3e réponse, verdict. Sans API ou sans quota, la partie continue avec
les questions préécrites : **le verdict ne dépend jamais du LLM**. `/quit` ou
Ctrl+C après une réponse rend un verdict partiel. Chaque partie est enregistrée
dans `games/` (non versionné), les incidents dans `games/errors.log`.

## Sur le site : contrôle d'entrée du musée

Depuis ce dossier, avec le même `.env` :

```powershell
python -m backend.main      # puis http://127.0.0.1:8000/pages/musee.html
```

**La clé** se met dans `IA or NOT BE/detective/.env` (créé à partir de
`.env.example`, jamais versionné), sur la ligne `GROQ_API_KEY=ta_clé`, sans
espaces. Relance le serveur après un changement. Au démarrage, il indique si une
clé est détectée.

Sans aucune clé, la fenêtre en demande une avant de commencer (le conservateur se
cache les yeux). Groq, xAI, Gemini, OpenAI, OpenRouter et Anthropic sont reconnus
à la forme de la clé ; Mistral se choisit dans la liste. La clé n'est envoyée
qu'à son fournisseur, un modèle est pris dans sa liste et vérifié, puis le tout
est écrit dans `.env`. Elle ne peut pas remplacer une clé déjà configurée.

À tout moment, « Passer le contrôle » (ou Échap), à confirmer, ouvre le musée. Un
rechargement de la page reprend la partie où elle en était.

`pages/musee.html` charge `frontend/chat.js` et `frontend/style.css` : le
détective s'affiche par-dessus le musée (devise, questions, rafale, billet de verdict),
puis laisse entrer, quel que soit le verdict. L'accès est retenu pour l'onglet ;
`musee.html?rejouer` relance le contrôle. Si le serveur ne répond pas, un bouton
« Entrer sans contrôle » évite de bloquer le musée (cas de GitHub Pages, qui
n'exécute pas Python). La barrière est côté navigateur : elle filtre le
parcours, elle ne protège aucun contenu.

`backend/main.py` ne sert que les fichiers du site (jamais `.env`, `games/` ni
le code), écoute sur `127.0.0.1` seulement et chronomètre les réponses
lui-même. Le collage et le rythme de frappe ne sont pas encore mesurés sur le
web.

### Démo

- **Sur ce PC :** double-clic sur `LANCER-LE-MUSEE.bat` (racine du
  projet) ou sur `demarrer_demo.bat`. La première fois, il installe ce qui manque
  (Python 3.11 et une connexion suffisent).
- **En ligne, avec un lien à partager :** `render.yaml` (racine du dépôt) décrit
  le service. Sur Render, crée un « Blueprint » depuis le dépôt, branche
  `chatbot_interface`, et saisis `GROQ_API_KEY` dans le tableau de bord. En ligne,
  Oculus est coupé, la fenêtre ne demande jamais de clé, et chaque visiteur
  consomme le quota de cette clé.

## Le moteur de décision

| Fichier | Rôle |
|---|---|
| `backend/engine/bayes.py` | moteur bayésien : mélange H-normal / H-joueur / R-naïf / R-adaptatif, canaux, postérieures complète et robuste, certitude |
| `backend/engine/capteurs.py` | contrat de capteur : canal, coûts, prérequis, abstention |
| `backend/engine/profil.py`, `matrice.py` | profil de session et matrice de dégradation (terminal, mobile, dictée, sans LLM, sans Oculus) |
| `backend/engine/minijeux.py` | étalon de recopie et rafale |
| `backend/scoring/likelihoods.yaml` | canal, coûts de falsification et prérequis de chaque signal |
| `backend/scoring/weights.yaml` | tous les réglages, chacun justifié (section `bayes`) |
| `backend/scoring/judge.py` | façade : verdict du moteur bayésien ; `judge_ancien` garde l'ancien calcul pour comparaison |

Capteurs **mesurés mais sans vote** tant que de vraies parties ne les ont pas
calibrés : rafale, composition plus rapide que la recopie, relance, juge de
contenu LLM (`bayes.juge_llm_vote: false`, mission section 3).

## Outils

| Commande | Usage |
|---|---|
| `python -m pytest -q -p no:langsmith` | tests hors ligne |
| `..\..\.venv\Scripts\python -m pytest tests/test_proprietes.py` | tests de propriétés (`hypothesis`, `requirements-dev.txt`) |
| `python scripts/rejouer_parties.py` | rejoue `games/` : étiquette, ancien moteur, P(IA) complète et robuste |
| `python scripts/bilan_parties.py [partie]` | débit de recopie, rafale, composition/recopie par tour, relance, verdict |
| `python scripts/adversaires_claude.py` | 3 adversaires simulés (local, sans API ; résultats « simulés, non validés ») |
| `python scripts/mesure_tokens.py` | jetons consommés par une partie réelle |
| `python scripts/test_oculus.py` | mesures du détecteur Oculus |

`scripts/partie_ia.py` est un outil de test local : jamais importé par le jeu,
jamais exposé dans la CLI. Résultats chiffrés : [`reports/eval.md`](reports/eval.md).

## Capteur Oculus

Détecteur local (`../models/oculus/`), chargé en arrière-plan dans un processus
séparé : s'il plante, le jeu continue. Il s'abstient pendant le chargement et
sous 8 mots ; son poids croît avec la longueur de la réponse. Indice faible du
canal CONTENU. `OCULUS_ENABLED=0` le coupe.
