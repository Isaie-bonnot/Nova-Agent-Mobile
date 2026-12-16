# Nova Agent Mobile

Application Android Flutter pour piloter séparément les agents NOVA et NovaOS.

## Build APK
Le workflow GitHub Actions `.github/workflows/android-apk.yml` compile l'APK automatiquement à chaque modification de `app/**`, ou manuellement depuis **Actions → Build Nova Agent Android APK → Run workflow**.

Après succès : ouvrir l'exécution du workflow, section **Artifacts**, télécharger `nova-agent-android-apk`, puis extraire `app-release.apk`.

## Connexion
Dans l'application, ouvrir ⚙️ et renseigner l'URL du serveur Nova Agent ainsi que le jeton configuré côté serveur. Le téléphone et le serveur doivent pouvoir communiquer. Pour un serveur local, utiliser l'adresse IP LAN du PC, pas `localhost` ni `10.0.2.2` (réservé à l'émulateur Android).

L'APK est une application cliente : elle ne démarre pas les workers PC et ne remplace pas le serveur. Les notifications push Firebase ne sont pas incluses dans cette version.

## Build local
Installer Flutter stable et Android SDK, puis :
```bash
cd app
bash tool/prepare_android.sh
flutter pub get
flutter build apk --release
```
