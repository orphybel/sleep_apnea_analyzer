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

> Menu (options) : rechercher / saisir une adresse, sites enregistrés, ajouter
> la page courante, définir la page par défaut, recharger, vue bureau/mobile,
> emplacement du fichier de configuration, quitter.

## Clavier virtuel (recherche et connexion)

Quand vous **cliquez sur un champ de saisie** d'un site (barre de recherche,
identifiant, mot de passe) avec le curseur, le **clavier virtuel Android TV**
s'affiche automatiquement — aucun clavier physique n'est nécessaire.

Pour taper une adresse ou lancer une recherche sans passer par le site, ouvrez
le menu → **« Rechercher / saisir une adresse… »** : un champ avec clavier
s'ouvre. Si vous tapez une adresse (`exemple.com`) elle est ouverte
directement ; sinon le texte est recherché sur Google.

## Pop-ups et onglets de publicité

Certains sites (dont wavewatch) ouvrent des **pop-ups / nouveaux onglets** de
pub qu'il faut fermer pour continuer. L'app les gère comme de vrais onglets
superposés :

- Le pop-up s'ouvre **par-dessus** la page courante.
- Un appui sur **Retour** (ou menu → *Fermer l'onglet*) **ferme l'onglet** et
  revient exactement sur la page d'origine, **avec son pop-up intact** — vous
  pouvez donc enchaîner les clics et terminer la procédure.
- La page d'accueil (premier onglet) n'est jamais fermée par Retour ; sur
  celle-ci Retour recule dans l'historique, puis quitte l'app.

## Adresses configurables (fichier texte)

L'app lit un fichier texte listant vos sites. Le site marqué d'une `*` est
**ouvert automatiquement au démarrage**.

- Emplacement du fichier (affiché dans le menu → *Emplacement du fichier de
  configuration*) :

  ```
  /sdcard/Documents/watch/sites.txt
  ```

  Ce dossier public est accessible depuis un explorateur de fichiers ou un PC.
  La **première fois**, l'app demande l'autorisation « Accès à tous les
  fichiers » (nécessaire sur Android 11+ pour écrire dans Documents) ; vous
  pouvez aussi la (ré)activer via le menu → *Autoriser l'accès aux fichiers*.
  Sans cette autorisation, l'app se rabat sur un dossier privé et le menu
  *Emplacement du fichier de configuration* indique le chemin réellement utilisé.

- Format (une ligne par site) :

  ```
  # Le site marqué d'une * est ouvert au démarrage.
  * WaveWatch | https://wavewatch.top/
  YouTube | https://www.youtube.com/tv
  Google | https://www.google.com/
  ```

### L'éditer depuis un PC Windows

Le plus simple est `adb` (débogage activé sur la TV) :

```bat
adb connect IP_DE_LA_TV:5555
adb pull /sdcard/Documents/watch/sites.txt sites.txt
:: éditez sites.txt dans le Bloc-notes, puis :
adb push sites.txt /sdcard/Documents/watch/sites.txt
```

Relancez ensuite l'application : elle s'ouvre sur l'adresse par défaut.

### Ou dans le code, avant de compiler

Pour intégrer des sites **dès l'installation** (sans éditer `sites.txt`),
modifiez la liste `defaultSites()` dans
[`app/src/main/java/top/wavewatch/tv/SiteStore.kt`](app/src/main/java/top/wavewatch/tv/SiteStore.kt) :

```kotlin
private fun defaultSites(): List<Site> = listOf(
    Site("WaveWatch", defaultHome),
    Site("YouTube", "https://www.youtube.com/tv"),
    Site("Google", "https://www.google.com/"),
)
private val defaultStartIndex = 0   // index du site ouvert au démarrage
```

Ces sites sont écrits dans `sites.txt` à la première ouverture. Note : si le
fichier `sites.txt` existe déjà sur l'appareil, il a la priorité — supprimez-le
(ou réinstallez) pour reprendre la liste du code.

### Ou directement sur la TV

Sans PC, le menu permet aussi d'**ajouter la page courante** à la liste, de la
**définir par défaut**, et de **gérer / supprimer** les sites — le fichier est
mis à jour automatiquement.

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
