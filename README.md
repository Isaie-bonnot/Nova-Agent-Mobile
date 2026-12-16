# Nova Agent — application, serveur et workers

Ce dépôt contient l'application Android dans `app/`, le serveur dans `server/` et les workers dans `worker/`.

## Architecture
- `app/`: client Flutter Android, avec deux espaces séparés NOVA et NOVAOS.
- `server/`: API FastAPI + base SQLite, authentification par jeton, messages, tâches, contrôles, décisions et suivi de l'application locale des patchs.
- `worker/`: un processus indépendant par projet.

## Build APK
Le workflow GitHub Actions `.github/workflows/android-apk.yml` compile l'APK Android.

## Démarrer le serveur
Python 3.11+ recommandé.

```powershell
python -m venv .venv
.venv\\Scripts\\activate
pip install -r server/requirements.txt
$env:NOVA_AGENT_TOKEN = "remplace-par-un-long-secret-aleatoire"
uvicorn server.main:app --host 0.0.0.0 --port 8787
```

L'URL locale à saisir dans l'app est `http://IP_DU_PC:8787`. Le téléphone et le PC doivent être sur le même réseau pour utiliser cette adresse.

## Configurer le fournisseur IA
Les workers utilisent une API compatible avec le format OpenAI Chat Completions. Configure les variables sur le PC avant de les lancer :

```powershell
$env:NOVA_AI_BASE_URL = "https://ton-fournisseur/v1"
$env:NOVA_AI_API_KEY = "ta-cle-api"
$env:NOVA_AI_MODEL = "nom-du-modele"
```

La clé reste dans les variables d'environnement du PC et ne doit jamais être commitée dans GitHub. Le fournisseur et le modèle sont interchangeables si le service expose `/chat/completions`. Attention : le contexte de code sélectionné est envoyé à ce fournisseur externe. N'utilise qu'un fournisseur de confiance et ne place jamais de secrets dans les fichiers du projet.

## Démarrer les deux workers
Dans deux terminaux séparés, avec le même jeton serveur et la configuration IA :

```powershell
python worker/main.py --agent NOVA
python worker/main.py --agent NOVAOS
```

Chaque worker clone ou vérifie uniquement le dépôt qui lui est associé (NOVA ou NovaOS), puis transmet à l'IA un petit contexte de fichiers en lecture seule. Les fichiers cachés, configurations usuelles, chemins de secrets et fichiers de clés/certificats sont exclus par filtrage. Le contexte est limité en taille et provient de la révision locale HEAD.

Après une proposition, l'application attend la décision humaine. Si elle est approuvée, le worker crée une branche `nova-agent/<projet>-task-<id>` dans un worktree Git séparé, vérifie le diff avec Git (`apply --numstat` et `apply --check`), puis applique le patch localement. Le dépôt de référence doit être propre et sur `main` ou `master`. Aucun push, aucune fusion, aucun changement de `main` et aucune commande fournie par l'IA ne sont exécutés. Les résultats restent dans le dossier local `~/.nova-agent/approved-worktrees` pour inspection.

## État réel
Cette branche contient une API authentifiée, un stockage SQLite, une file de tâches, des messages, les commandes run/pause/stop, les décisions, deux workers indépendants, un adaptateur IA configurable, un validateur de propositions de patchs et des tests automatisés.

**Limite actuelle :** l'application locale de patchs approuvés est implémentée, mais doit encore être validée par la CI et testée sur les vrais dépôts. Elle ne pousse rien sur GitHub et ne fusionne rien. Les tests d'intégration mobile/serveur, les notifications push et le déploiement distant restent à développer. Toute fusion ou publication doit être faite séparément après inspection humaine.
