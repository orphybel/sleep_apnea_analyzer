# WaveWatch TV

Application **Android TV** qui ouvre le site [wavewatch.top](https://wavewatch.top/)
en plein écran et permet de le parcourir facilement avec la **télécommande**.

Le site n'étant pas conçu pour la navigation directionnelle d'une TV, l'app
affiche un **curseur virtuel** que l'on déplace avec les flèches, comme une
souris. C'est la méthode la plus fiable pour naviguer sur n'importe quel site
depuis un canapé.

## Commandes (télécommande)

| Touche | Action |
| --- | --- |
| Flèches ◀ ▲ ▶ ▼ | Déplacer le curseur (accélère si maintenu) |
| Curseur au bord de l'écran | Fait défiler la page |
| OK / Entrée | Cliquer là où se trouve le curseur |
| OK maintenu **ou** Menu | Ouvrir les options (utile si la télécommande n'a pas de touche Menu) |
| Retour | Page précédente (quitte l'app après la page d'accueil) |

> Options : recharger, accueil, précédent/suivant, bascule vue bureau/mobile, quitter.

Le curseur s'estompe automatiquement après quelques secondes d'inactivité et
réapparaît dès qu'on bouge, pour ne pas gêner la lecture vidéo.

## Fonctionnalités

- WebView plein écran avec JavaScript, cookies, stockage local et lecture
  automatique des médias.
- Support de la **vidéo en plein écran** (bouton plein écran des lecteurs web).
- Lanceur **Android TV (Leanback)** avec bannière, et lanceur classique pour
  téléphones/tablettes (`minSdk 21`).
- Bascule **vue bureau / mobile** (change le User-Agent) depuis le menu, utile
  si la mise en page mobile n'est pas idéale sur grand écran.

## Compilation

### Option A — GitHub Actions (aucune installation)

À chaque `push`, le workflow [`.github/workflows/build.yml`](../.github/workflows/build.yml)
compile l'APK de debug. Récupérez-le dans l'onglet **Actions** du dépôt →
dernier run → section **Artifacts** → `WaveWatchTV-debug-apk`.

### Option B — En local

Prérequis : JDK 17 et le SDK Android (via Android Studio ou `sdkmanager`).

```bash
cd WaveWatchTV
./gradlew :app:assembleDebug
# APK généré dans app/build/outputs/apk/debug/app-debug.apk
```

## Installation sur la TV

L'APK est en *debug* (signé avec la clé de debug) : parfait pour un usage
personnel par chargement latéral (sideload).

1. Sur la TV : **Paramètres → Système → Options développeur → Sources
   inconnues / Débogage USB** (activer).
2. Transfert via `adb` :

   ```bash
   adb connect <IP_DE_LA_TV>:5555
   adb install -r app-debug.apk
   ```

   ou copiez l'APK sur une clé USB et installez-le avec un explorateur de
   fichiers (ex. « Downloader » / « X-plore ») sur la TV.

L'app apparaît ensuite sur l'écran d'accueil Android TV sous le nom
**WaveWatch TV**.

## Structure

```
WaveWatchTV/
├── app/
│   ├── build.gradle.kts
│   └── src/main/
│       ├── AndroidManifest.xml
│       ├── java/top/wavewatch/tv/
│       │   ├── MainActivity.kt      # WebView, plein écran vidéo, menu
│       │   └── CursorLayout.kt      # curseur virtuel piloté à la télécommande
│       └── res/                     # icône, bannière TV, curseur, thème
├── build.gradle.kts
├── settings.gradle.kts
└── gradlew
```

## Changer de site

L'URL de départ est dans `app/src/main/res/values/strings.xml`
(`home_url`). Modifiez-la pour pointer vers un autre site si besoin.
