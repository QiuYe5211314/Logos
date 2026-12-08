#!/usr/bin/env bash
# Install the optional Obsidian companion plugin that adds the index toggle to
# the Graph Filters panel. It writes only inside the selected vault.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VAULT="${1:-$HOME/QiuYe/Appunti/Appunti}"
PLUGIN_ID="logos-graph-filter"
SOURCE="$ROOT/obsidian/$PLUGIN_ID"
TARGET="$VAULT/.obsidian/plugins/$PLUGIN_ID"

[[ -d "$VAULT/.obsidian" ]] || {
  printf 'logos-obsidian-install: vault Obsidian non trovato: %s\n' "$VAULT" >&2
  exit 1
}
[[ -f "$SOURCE/main.js" ]] || {
  printf 'logos-obsidian-install: plugin non trovato: %s\n' "$SOURCE" >&2
  exit 1
}

mkdir -p "$TARGET"
install -m 0644 "$SOURCE/manifest.json" "$TARGET/manifest.json"
install -m 0644 "$SOURCE/main.js" "$TARGET/main.js"
install -m 0644 "$SOURCE/styles.css" "$TARGET/styles.css"

python3 - "$VAULT" "$PLUGIN_ID" <<'PY'
import json
import shutil
import sys
from pathlib import Path

vault = Path(sys.argv[1])
plugin_id = sys.argv[2]
path = vault / ".obsidian" / "community-plugins.json"
if path.exists():
    shutil.copy2(path, path.with_suffix(path.suffix + ".logos-backup"))
    data = json.loads(path.read_text(encoding="utf-8"))
else:
    data = []
if plugin_id not in data:
    data.append(plugin_id)
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"abilitato {plugin_id} in {path}")
PY

printf 'Installato in %s\n' "$TARGET"
printf 'Ricarica Obsidian (Ctrl+P -> Reload app without saving) per caricare il plugin.\n'
printf 'Nel Grafo: ingranaggio -> Filters -> "Nascondi indice Logos".\n'
