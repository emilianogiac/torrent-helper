# torrent-helper

A post-download file router for qBittorrent. Automatically moves or copies completed torrents to the right destination based on configurable rules.

## How it works

1. qBittorrent calls `torrent-router` when a torrent completes, passing metadata as CLI flags.
2. The tool loads `config.yaml` and evaluates each rule top-to-bottom — first match wins, with AND logic within a rule.
3. The matched rule's destination (or `default_dest` as fallback) determines where files go.
4. Files are transferred via `rsync` — either locally or over SSH to a remote host.
5. `move` action: uses `rsync --remove-source-files` then cleans up empty directories. `copy` action: leaves the source intact.

## Requirements

- Python 3.11+
- `rsync` in `PATH`
- `ssh` in `PATH` (remote destinations only)
- Local destination paths must be mounted before the script runs

## Quick start

**1. Install dependencies:**

```bash
uv sync
```

**2. Create your config file:**

```bash
cp config.example.yaml config.yaml
```

Edit `config.yaml` to define your destinations and rules (see [Configuration](#configuration) below).

**3. Test with a dry run:**

```bash
torrent-router --name "My.Show.S01E01" --path "/downloads/My.Show.S01E01" --size 1500000000 --config config.yaml --dry-run --verbose
```

**4. Wire up qBittorrent** — in Options → Downloads → "Run external program on torrent completion":

```
torrent-router --name "%N" --path "%F" --category "%L" --tags "%G" --size "%Z" --config /path/to/config.yaml
```

## CLI reference

```
torrent-router --name <name> --path <path> --size <bytes> [--category <label>] [--tags <comma,list>] [--config <path>] [--dry-run] [--verbose]
```

| Flag | qBittorrent variable | Required | Description |
|---|---|---|---|
| `--name` | `%N` | Yes | Torrent name |
| `--path` | `%F` | Yes | Content path |
| `--size` | `%Z` | Yes | Total size in bytes |
| `--category` | `%L` | No | Category label |
| `--tags` | `%G` | No | Comma-separated tags |
| `--config` | — | No | Path to config YAML (default: `config.yaml`) |
| `--dry-run` | — | No | Log actions without moving any files |
| `--verbose` | — | No | Enable debug logging |

## Configuration

See `config.example.yaml` for a fully annotated example.

### Top-level keys

| Key | Required | Default | Description |
|---|---|---|---|
| `default_action` | No | `move` | Action to use when a rule does not specify one (`move` or `copy`) |
| `default_dest` | Yes | — | Destination key to use when no rule matches |
| `log_file` | No | `./tmp/torrent_router.log` | Path to the log file |
| `destinations` | Yes | — | Named map of transfer destinations |
| `rules` | No | — | Ordered list of routing rules |

### Destinations

Local destination:

```yaml
destinations:
  inbox:
    path: /mnt/nas1/Inbox
```

Remote destination (SSH):

```yaml
destinations:
  movies:
    path: /Media/Movies
    host: nas2.local
    user: media
    port: 22           # optional, default 22
    ssh_key: ~/.ssh/id_nas2  # optional, default SSH agent
```

### Rules

Rules are evaluated top-to-bottom. The first matching rule wins. All conditions within a rule must be true (AND logic).

```yaml
rules:
  - name: "Movies to NAS"
    match:
      category: movies
      min_size_gb: 1
    dest: movies
    action: move
```

**Rule fields:**

| Field | Required | Description |
|---|---|---|
| `name` | Yes | Human-readable label for logs |
| `match` | Yes | One or more match conditions (all must be true) |
| `dest` | Yes | Destination key from the `destinations` map |
| `action` | No | `move` or `copy` — overrides `default_action` for this rule |

**Match conditions:**

| Condition | Type | Description |
|---|---|---|
| `category` | string | Exact match against the torrent category, case-insensitive |
| `extensions` | list | Matches if ANY file in the torrent has one of the listed extensions (case-insensitive, leading dot optional) |
| `name_regex` | string | Python regex matched against the torrent name, case-insensitive |
| `tags` | list | Torrent must have ALL listed tags |
| `min_size_gb` | number | Minimum total torrent size in gigabytes |
| `max_size_gb` | number | Maximum total torrent size in gigabytes |

### Example config

```yaml
default_action: move
default_dest: inbox
log_file: /var/log/torrent_router.log

destinations:
  inbox:
    path: /mnt/nas1/Inbox

  movies:
    path: /Media/Movies
    host: nas2.local
    user: media

  tv:
    path: /Media/TV

rules:
  - name: "TV shows by category"
    match:
      category: tv
    dest: tv

  - name: "Movies by size and extension"
    match:
      extensions: [mkv, mp4]
      min_size_gb: 1
    dest: movies
    action: move
```

## Running tests

```bash
uv run pytest
```

## License

See `LICENSE`.
