# sleep_apnea_analyzer — analyseur d'apnée du sommeil

Analyse **approximative** de vos données de sommeil (SpO₂ + pouls) pour repérer
d'éventuelles **désaturations en oxygène** liées aux apnées du sommeil.

> ⚠️ **Ce n'est pas un dispositif médical** et il ne pose aucun diagnostic. Les
> valeurs calculées (ODI, sévérité) sont des *approximations* de l'indice
> d'apnées-hypopnées (IAH). En cas de doute ou de symptômes (ronflements,
> somnolence, fatigue), consultez un médecin du sommeil.

Deux sources sont gérées :

| Source | Nature | Ce qu'on en tire |
|--------|--------|------------------|
| **Oxymètre Viatom** (Checkme O2 / Sleep O2 Pro) — CSV | courbe SpO₂/pouls toutes les ~4 s | **vrai ODI par événement**, T90, plus longue désaturation, pics de pouls, estimation de sévérité |
| **Montre Samsung** (export Samsung Health) | résumés par nuit + SpO₂ agrégée par ~10 min | **tendances multi-nuits**, nuits à risque, courbe grossière d'une nuit |

L'oxymètre au doigt est la source **fiable** pour détecter les apnées ; la montre
sert surtout à suivre les **tendances** sur plusieurs semaines.

---

## Deux façons de l'utiliser

### 1. Appli hors-ligne (aucune installation) — recommandé pour un usage simple

Ouvrez **`web/analyseur.html`** dans votre navigateur (double-clic sur le fichier).
Puis :

- **Oxymètre** : glissez-déposez votre fichier `Checkme_O2_*.csv` (ou bouton « Choisir un fichier CSV »).
- **Samsung** : cliquez sur « **Choisir un dossier Samsung** » et sélectionnez le dossier
  d'export Samsung Health (celui qui contient les fichiers `com.samsung.*.csv` et le
  sous-dossier `jsons/`).

Tout est calculé **localement dans le navigateur** : aucune donnée n'est envoyée sur Internet.

### 2. Script Python (rapport HTML détaillé)

```bash
pip install -r requirements.txt

# Oxymètre Viatom
python analyse.py mon_fichier_Checkme_O2.csv -o rapport.html

# Export Samsung Health (indiquer le DOSSIER)
python analyse.py chemin/vers/export_samsung -o tendances.html

# Ouvrir automatiquement le rapport
python analyse.py mon_fichier.csv --ouvrir
```

La source (Viatom / Samsung) est détectée automatiquement. Le rapport HTML est
autonome (graphiques intégrés) et partageable en un seul fichier.

---

## Ce qui est mesuré (côté oxymètre)

- **ODI-3 % / ODI-4 %** : nombre de désaturations d'oxygène par heure (chute de 3 %
  ou 4 % sous la ligne de base, ≥ 10 s). C'est l'approximation de l'IAH.
- **Sévérité estimée** : `< 5` normal · `5–15` léger · `15–30` modéré · `> 30` sévère.
- **SpO₂ minimale / moyenne**, **T90** (temps passé sous 90 %).
- **Plus longue désaturation**, **accélérations du pouls** (proxy de micro-éveils).

Les seuils sont définis une seule fois dans [`apnea/analysis.py`](apnea/analysis.py)
et repris à l'identique dans l'appli web pour des résultats cohérents.

## Structure du projet

```
analyse.py            # interface en ligne de commande
apnea/
  analysis.py         # moteur de détection (ODI, métriques, sévérité) — SOURCE DE VÉRITÉ
  trends.py           # tendances Samsung multi-nuits
  parsers/
    viatom.py         # lecture CSV oxymètre Viatom
    samsung.py        # lecture export Samsung Health (+ binning 10 min)
  report.py           # rapport HTML (matplotlib)
  recording.py        # structures de données
  synthetic.py        # génération d'une nuit de test à désaturations connues
web/analyseur.html    # appli hors-ligne (JS pur, mêmes seuils)
samples/              # échantillons Viatom + Samsung + nuit synthétique
tests/                # tests (pytest)
```

## Tests

```bash
pip install pytest
python -m pytest tests/ -q
```

## Limites

- Approximatif, **non médical** ; l'ODI est un proxy de l'IAH, pas l'IAH lui-même.
- Samsung agrège la SpO₂ par tranches de ~10 min → tendances utiles mais **pas de
  vrai ODI par événement** (impossible de séparer les apnées). Le vrai ODI vient
  de l'oxymètre.
- Un capteur mal positionné (doigt/poignet) produit des artefacts filtrés au mieux.
