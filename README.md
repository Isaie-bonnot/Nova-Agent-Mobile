# Nova Agent — application, serveur et workers

Ce dépôt contient l'application Android dans `app/`, le serveur dans `server/` et les workers dans `worker/`.

## Architecture
- `app/`: client Flutter Android, avec deux espaces séparés NOVA et NOVAOS.
- `server/`: API FastAPI + base SQLite, authentification par jeton, messages, tâches, contrôles et décisions.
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

## Démarrer les deux workers
Dans deux terminaux séparés, avec le même jeton :

```powershell
python worker/main.py --agent NOVA
python worker/main.py --agent NOVAOS
```

## État réel
Cette branche ajoute une première fondation fonctionnelle : API authentifiée, stockage SQLite, file de tâches, messages, contrôles run/pause/stop, décisions et communication des workers.

**Limite actuelle :** les workers sont encore des workers de transport. Ils récupèrent les tâches et signalent leur réception, mais ne génèrent pas de code, ne modifient pas les dépôts NOVA/NovaOS et n'exécutent aucune commande. Le moteur IA, l'exécution contrôlée, les tests, les notifications push et le déploiement distant restent à développer. Toute modification des dépôts de projets devra passer par une branche et une validation humaine avant fusion.
