# Vélo — suivi du réseau V'Lille en ligne de commande

Outil Python en ligne de commande (projet Langage Interprété — ISEN Lille 2026–2027) qui exploite les données ouvertes GBFS du réseau V'Lille.

## Installation

1. Installer [uv](https://docs.astral.sh/uv/) :
   - Linux / macOS : `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - Windows (PowerShell) : `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
2. Cloner le dépôt : `git clone https://github.com/RomainGeiger/JeSuisUnVelo.git && cd JeSuisUnVelo`
3. Installer l'outil : `uv tool install .`
4. Initialiser l'outil : `velo init`

En développement : `uv sync`, puis `uv run pytest`, `uv run ruff check .` et `uv run velo --help`.

## Configuration (`config.yaml`)

`velo init` génère `~/.config/velo/config.yaml`. Ce fichier est validé avec `pydantic` au démarrage de chaque commande : en cas de valeur invalide, l'outil affiche le nom du réglage concerné et s'arrête avec un code non nul.

| Réglage | Défaut | Contrainte |
|---|---|---|
| `network.gbfs_url` | URL du `gbfs.json` de V'Lille | obligatoire |
| `network.name` | `V'Lille` | texte |
| `data.folder` | `~/.local/share/velo` | chemin du dossier de données |
| `refresh.max_age_days` | 7 | entier >= 1 |
| `collect.interval_seconds` | 120 | entier >= 60 |
| `alerts.low_bikes` / `alerts.low_docks` | 2 / 2 | entier >= 0 |
| `dashboard.refresh_seconds` | 60 | entier >= 60 |
| `logging.level` | `INFO` | DEBUG, INFO, WARNING, ERROR, CRITICAL |

Ordre de priorité sur toutes les commandes : **option CLI > `config.yaml` > valeur par défaut du code**.

## Commandes disponibles

- `velo init [--force]` : crée `config.yaml`, le dossier de données et télécharge les 3 fichiers statiques (`system_information`, `station_information`, `vehicle_types`).
- `velo refresh` : retélécharge les 3 fichiers statiques du réseau.
- `velo status` : affiche l'état global du réseau en temps réel et signale si les fichiers statiques sont périmés.
- `velo station list` / `velo station search <texte>` : liste toutes les stations ou cherche par expression régulière.
- `velo favorites [add <id> | remove <id>]` : affiche et gère jusqu'à 10 stations favorites (`favorites.json`).
- `velo alerts [--low-bikes N] [--low-docks N]` : classe les stations hors service, presque vides ou presque pleines.
- `velo collect [--interval S] [--duration D | --until "AAAA-MM-JJ HH:MM" | --once]` : enregistre périodiquement les relevés dans `history/AAAA-MM-JJ.csv`.
- `velo history [--from AAAA-MM-JJ] [--to AAAA-MM-JJ]` : reconstitue et affiche les périodes collectées.
- `velo dashboard` et `velo query --metric ...` : en cours d'intégration (Membre 4).

## Choix de conception

### États d'une station
- **Hors service** : au moins un des champs `is_installed`, `is_renting` ou `is_returning` vaut `false` (une station qui ne permet pas à la fois le retrait et le retour ne remplit pas un service complet).
- **Vide / presque vide** : station en service avec `0` vélo (vide) ou `bikes <= alerts.low_bikes` (presque vide).
- **Pleine / presque pleine** : station en service avec `0` place libre (pleine) ou `docks <= alerts.low_docks` (presque pleine).
- Une station hors service est exclue des compteurs vides/pleines et n'apparaît jamais une seconde fois dans `velo alerts`.

### Expressions régulières (`velo station search`)
La recherche utilise `re.search` (correspondance partielle) avec `re.IGNORECASE` (insensible à la casse). Les accents sont retirés à la fois sur le nom des stations et sur le motif saisi via `unicodedata.normalize("NFD", ...)`, sans forcer `.lower()` sur le motif afin de préserver les classes régulières comme `\D` ou `\S`.

### Détection des périodes (`velo history`)
Deux relevés consécutifs appartiennent à la même période tant que leur écart reste strictement inférieur à `3 × collect.interval_seconds`. Ce seuil tolère jusqu'à deux relevés manqués (coupure réseau ponctuelle ou `last_updated` inchangé côté serveur) tout en séparant nettement deux sessions de collecte distinctes, y compris à cheval sur minuit.
