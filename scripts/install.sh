#!/usr/bin/env bash
# Install Logos without putting a .venv or symlink inside the Omarchy plugin
# folder: Omarchy rejects symlinks in plugins and uv environments contain them.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLUGIN_ID="qiuye.logos"
PLUGIN_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/$PLUGIN_ID"

say() { printf '%s\n' "$*"; }
fail() { printf 'logos-install: %s\n' "$*" >&2; exit 1; }

command -v uv >/dev/null 2>&1 || fail "uv non trovato: https://docs.astral.sh/uv/"
command -v logos >/dev/null 2>&1 || say "nota: ~/.local/bin non è nel PATH della shell corrente"

say "Installo l'engine da $ROOT/engine"
uv tool install --force --editable "$ROOT/engine"

say "Installo il plugin in $PLUGIN_DIR"
mkdir -p "$PLUGIN_DIR"
if [[ "$ROOT" != "$PLUGIN_DIR" ]]; then
  install -m 0644 "$ROOT/manifest.json" "$PLUGIN_DIR/manifest.json"
  install -m 0644 "$ROOT/BarWidget.qml" "$PLUGIN_DIR/BarWidget.qml"
  rm -f "$PLUGIN_DIR/Main.qml"
  rm -rf "$PLUGIN_DIR/ui"
  cp -a "$ROOT/ui" "$PLUGIN_DIR/ui"
  if [[ -d "$ROOT/i18n" ]]; then
    rm -rf "$PLUGIN_DIR/i18n"
    cp -a "$ROOT/i18n" "$PLUGIN_DIR/i18n"
  fi
fi
rm -f "$PLUGIN_DIR/Main.qml"

# Never leave a developer virtualenv inside the plugin: omarchy-plugin-validate
# follows the directory and rejects the symlinks uv creates there.
if [[ -e "$PLUGIN_DIR/engine/.venv" ]]; then
  fail "trovato $PLUGIN_DIR/engine/.venv: rimuovilo, il plugin non può contenerlo"
fi

if command -v omarchy >/dev/null 2>&1; then
  omarchy plugin validate "$PLUGIN_DIR" || fail "manifest del plugin non valido"
  omarchy-shell shell rescanPlugins >/dev/null 2>&1 || true
  omarchy plugin enable "$PLUGIN_ID" >/dev/null 2>&1 || true
  omarchy-shell shell rescanPlugins >/dev/null 2>&1 || true
fi

say "Fatto. Metti l'icona sulla barra (se non c'è già):"
say "  omarchy bar put $PLUGIN_ID --section right"
say "Poi apri il pannello con il click sull'icona o con:"
say "  omarchy-shell shell summon $PLUGIN_ID"
say "La chiave si può salvare dalla sezione Modello AI del pannello, oppure con:"
say "  logos config init"
say "  printf '%s\\n' \"\$DEEPSEEK_API_KEY\" | logos config set-key"
