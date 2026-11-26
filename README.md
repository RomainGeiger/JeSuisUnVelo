# Vélo — suivi du réseau V'Lille en ligne de commande

Outil Python (projet ISEN Lille 2026–2027) qui exploite les données ouvertes GBFS du réseau V'Lille.

## Installation

1. Installer [uv](https://docs.astral.sh/uv/) :
   - Linux / macOS : `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - Windows (PowerShell) : `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
2. Récupérer le dépôt : `git clone <url-du-depot> && cd <dossier>`
3. Installer la commande : `uv tool install .`
4. Premier lancement : `velo init`

Pour développer : `uv sync`, puis `uv run pytest`, `uv run ruff check .` et `uv run velo --help`.

## Configuration (`config.yaml`)

`velo init` crée `~/.config/velo/config.yaml` (la variable d'environnement `VELO_CONFIG` permet d'utiliser un autre
chemin). Le fichier est validé au démarrage de **chaque** commande : une valeur invalide produit un message qui nomme le
réglage fautif (ex. `Réglage 'collect.interval_seconds' invalide : doit être >= 60`).

| Réglage | Défaut | Contrainte |
|---|---|---|
| `network.gbfs_url` | URL du `gbfs.json` de V'Lille | obligatoire, http(s) |
| `network.name` | `V'Lille` | texte non vide |
| `data.folder` | `~/.local/share/velo` | texte non vide |
| `refresh.max_age_days` | 7 | entier >= 1 |
| `collect.interval_seconds` | 120 | entier >= 60 |
| `alerts.low_bikes` / `alerts.low_docks` | 2 / 2 | entier >= 0 |
| `dashboard.refresh_seconds` | 60 | entier >= 60 |
| `logging.level` | `INFO` | DEBUG, INFO, WARNING, ERROR, CRITICAL |

Priorité appliquée partout : **option de la commande > `config.yaml` > valeur par défaut du code**
(`config.resolve_param`). Seule l'URL de `gbfs.json` est lue dans la configuration ; les autres URLs sont découvertes
dans ce manifeste.

Les messages techniques sont écrits avec `logging` sur la console (stderr) et dans `<data.folder>/velo.log`.

## Commandes

### `velo init [--force]`
Crée `config.yaml` (sans écraser un fichier existant, sauf avec `--force`), le dossier de données, puis télécharge
`system_information`, `station_information` et `vehicle_types`. Si le réseau est indisponible, la configuration et les
dossiers sont conservés et un avertissement est affiché (code de sortie 0).

### `velo refresh`
Retélécharge les 3 fichiers dans `<data.folder>/vlille/` et affiche la date et le nombre de stations. Les fichiers
sont validés avant d'être écrits : si un flux est invalide, l'ancien cache reste intact.

<!-- TODO (membres 2, 3, 4) : status, station, favorites, alerts, dashboard, collect, history, query -->

## Choix de conception

### États d'une station
- **Hors service** : `is_installed`, `is_renting` et `is_returning` ne sont pas *tous* vrais. Une station qui ne permet
  ni de prendre ni de rendre un vélo est inutilisable (c'est le cas des stations de V'Lille avec
  `is_renting: false` et `is_returning: false`) ; si un seul des deux est faux, elle ne remplit plus sa fonction
  complète, on la considère donc aussi hors service.
- **Vide** : en service et 0 vélo. **Presque vide** : en service et vélos <= `alerts.low_bikes`.
- **Pleine** : en service et 0 place libre. **Presque pleine** : en service et places libres <= `alerts.low_docks`.
- Une station hors service n'est jamais comptée comme vide ou pleine : ses compteurs ne sont pas fiables.

### Découverte des flux GBFS
Le manifeste de V'Lille ne publie que la langue `en` : `discover_feeds` essaie la langue demandée (`fr`) puis se replie
sur la première langue disponible.

### Dates
Les timestamps GBFS (secondes Unix) sont convertis en heure locale `Europe/Paris` (module `zoneinfo`, `tzdata`
fournit les fuseaux sous Windows).

<!-- TODO (équipe) : expressions régulières de `station search`, seuil de détection des périodes -->
