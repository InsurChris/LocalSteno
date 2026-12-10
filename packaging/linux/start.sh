#!/bin/sh
# Startet die Live-Transkription, mit --diktat das Diktat, mit --pruefen nur eine Selbstprüfung.
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
data=${XDG_DATA_HOME:-"$HOME/.local/share"}
case "$data" in /*) ;; *) data="$HOME/.local/share" ;; esac
spr=${LOCALSTENO_SPRACHE:-}
[ -n "$spr" ] || spr=$(cat "$data/LocalSteno/sprache.txt" 2>/dev/null || true)
case "$spr" in de|en) ;; *) case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) spr=de ;; *) spr=en ;; esac ;; esac
t() { if [ "$spr" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
python="$data/LocalSteno/venv/bin/python"
if [ ! -x "$python" ]; then
  printf '%s\n' "$(t 'Bitte zuerst packaging/linux/installieren.sh ausführen.' 'Please run packaging/linux/installieren.sh first.')" >&2
  exit 1
fi
export TRANSKRIPT_STARTWEICHE=1
cd "$root"
case "${1:-}" in
  --pruefen) exec "$python" "$root/pruefen.py" ;;
  --diktat) shift; exec "$python" "$root/diktat/diktat.py" "$@" ;;
  *) exec "$python" "$root/transkript_gui.py" "$@" ;;
esac
