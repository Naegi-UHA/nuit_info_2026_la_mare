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

**Rien à installer.** Ouvre `pages/musee.html` (Live Server, GitHub Pages ou même
depuis le disque) : le conservateur demande une clé API, et la partie commence.
Une connexion internet suffit.

- **Fournisseurs :** Groq, xAI (Grok), Google Gemini, OpenAI, Perplexity,
  OpenRouter, Anthropic et Mistral. La forme de la clé suffit à reconnaître la
  plupart ; sinon, un bouton par fournisseur. « Continuer sans clé » joue avec les
  questions préécrites.
- **Où va la clé :** elle reste dans l'onglet (`sessionStorage`) et n'est envoyée
  qu'à son fournisseur. Rien n'est écrit sur le disque ; fermer l'onglet l'oublie.
- **Comment :** le même moteur Python tourne dans la page (Pyodide, chargé depuis
  jsDelivr, quelques secondes la première fois). Recharger la page recommence la
  partie.

« Passer le contrôle » (ou Échap), à confirmer, ouvre le musée à tout moment.
Après le verdict, quel qu'il soit, le visiteur entre. `musee.html?rejouer`
relance le contrôle. La barrière est côté navigateur : elle filtre le parcours,
elle ne protège aucun contenu.

**Après toute modification de `backend/`, `config/` ou `data/`**, regénère le
paquet lu par le navigateur (un test le vérifie) :

```powershell
python scripts/construire_web.py
```

### Variante avec serveur local (facultative)

`python -m backend.main` (ou `demarrer_demo.bat`) sert le musée sur
http://127.0.0.1:8000/pages/musee.html. La clé vient alors de
`IA or NOT BE/detective/.env` (`GROQ_API_KEY=ta_clé`, jamais versionné), les temps
de réponse sont chronométrés côté serveur et un rechargement reprend la partie.
`render.yaml` (racine) décrit un hébergement de cette variante.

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
