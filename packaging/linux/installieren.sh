#!/bin/sh
# Richtet LocalSteno für den angemeldeten Benutzer ein. Nicht mit sudo starten.
# Optionen: --ohne-sudo (keine Systempakete), --cuda (NVIDIA), --ohne-cuda, --ja (ohne Rückfragen)
set -eu
data=${XDG_DATA_HOME:-"$HOME/.local/share"}
case "$data" in /*) ;; *) data="$HOME/.local/share" ;; esac
# Sprache wie im Programm: Umgebung, gespeicherte Wahl, Systemsprache
spr=${LOCALSTENO_SPRACHE:-}
[ -n "$spr" ] || spr=$(cat "$data/LocalSteno/sprache.txt" 2>/dev/null || true)
case "$spr" in de|en) ;; *) case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) spr=de ;; *) spr=en ;; esac ;; esac
t() { if [ "$spr" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
fehler() { printf '%s %s\n' "$(t 'Abbruch:' 'Aborted:')" "$1" >&2; exit 1; }
abschluss() {
  code=$?
  trap - EXIT
  [ "$code" -eq 0 ] || printf '%s\n' "$(t 'Die Einrichtung wurde abgebrochen. Bitte die Meldung darüber prüfen und das Skript erneut starten.' 'Setup was aborted. Please check the message above and run the script again.')" >&2
  exit "$code"
}
trap abschluss EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

sudo_erlaubt=1; cuda=fragen; ja=0
for a in "$@"; do
  case "$a" in
    --ohne-sudo) sudo_erlaubt=0 ;;
    --cuda) cuda=ja ;;
    --ohne-cuda) cuda=nein ;;
    --ja) ja=1 ;;
    *) fehler "$(t 'Unbekannte Option:' 'Unknown option:') $a" ;;
  esac
done
[ "$(id -u)" -ne 0 ] || fehler "$(t 'Bitte ohne sudo starten. Das Skript fragt selbst, wenn es Systempakete braucht.' 'Please run without sudo. The script asks by itself when it needs system packages.')"

frage() { # frage TEXT -> 0 bei Ja
  [ "$ja" -eq 1 ] && return 0
  [ -t 0 ] || return 1
  printf '%s %s ' "$1" "$(t '[j/N]' '[y/N]')"; read -r antwort || return 1
  case "$antwort" in j|J|ja|Ja|y|Y) return 0 ;; *) return 1 ;; esac
}

root=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
venv="$data/LocalSteno/venv"

printf '%s\n' "$(t '1/4 Systempakete' '1/4 System packages')"
pakete='python3-venv pulseaudio-utils xclip xdotool wl-clipboard wtype libxcb-cursor0 libegl1 libxkbcommon-x11-0 libpulse0'
if command -v dpkg-query >/dev/null 2>&1; then
  fehlend=''
  for p in $pakete; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || fehlend="$fehlend $p"
  done
  if [ -n "$fehlend" ]; then
    printf '%s%s\n' "$(t 'Es fehlen:' 'Missing:')" "$fehlend"
    if [ "$sudo_erlaubt" -eq 1 ] && frage "$(t 'Jetzt mit sudo apt installieren?' 'Install now with sudo apt?')"; then
      sudo apt-get update
      # shellcheck disable=SC2086
      sudo apt-get install -y $fehlend
    else
      printf '%s sudo apt install%s\n' "$(t 'Bitte selbst nachholen:' 'Please install yourself:')" "$fehlend"
    fi
  fi
else
  printf '%s\n' "$(t 'Kein Debian/Ubuntu erkannt. Bitte die Entsprechungen dieser Pakete selbst installieren:' 'No Debian/Ubuntu detected. Please install the equivalents of these packages yourself:')" "  $pakete"
fi

printf '%s\n' "$(t '2/4 Python-Umgebung' '2/4 Python environment')"
python=''
for k in python3.12 python3.13 python3.14 python3.11 python3; do
  if command -v "$k" >/dev/null 2>&1 && "$k" -c 'import sys,venv; raise SystemExit(not (3,11)<=sys.version_info[:2]<=(3,14))' 2>/dev/null; then python=$k; break; fi
done
[ -n "$python" ] || fehler "$(t 'Python 3.11 bis 3.14 mit dem Paket python3-venv wird gebraucht.' 'Python 3.11 to 3.14 with the package python3-venv is needed.')"
"$python" -m venv "$venv" || fehler "$(t 'Die Python-Umgebung ließ sich nicht anlegen (Paket python3-venv?).' 'The Python environment could not be created (package python3-venv?).')"
"$venv/bin/python" -m pip install --upgrade pip
"$venv/bin/python" -m pip install --only-binary=:all: -r "$root/requirements-linux.txt"

printf '%s\n' "$(t '3/4 Grafikkarte' '3/4 Graphics card')"
if [ "$cuda" = fragen ]; then
  cuda=nein
  if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi >/dev/null 2>&1; then
    frage "$(t 'NVIDIA-Karte gefunden. Beschleunigung laden (über 1 GB, NVIDIA-Lizenz)?' 'NVIDIA card found. Download acceleration (over 1 GB, NVIDIA license)?')" && cuda=ja
  fi
fi
if [ "$cuda" = ja ]; then "$venv/bin/python" -m pip install --only-binary=:all: -r "$root/requirements-cuda.txt"
else printf '%s\n' "$(t 'Ohne NVIDIA-Pakete, gerechnet wird auf dem Prozessor.' 'Without NVIDIA packages, computing on the processor.')"; fi

printf '%s\n' "$(t '4/4 Einträge im Anwendungsmenü' '4/4 Application menu entries')"
chmod +x "$root/packaging/linux/start.sh" "$root/packaging/linux/diktat-toggle" "$root/packaging/linux/rechte-einfuegen.sh"
PYTHONPATH="$root" "$venv/bin/python" -c 'import sys
from plattform.autostart.linux import programmeintraege_schreiben
for p in programmeintraege_schreiben(sys.argv[1], sys.argv[2]): print("  ", p)' "$root" "$data"
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$data/applications" 2>/dev/null || true
fi
"$root/packaging/linux/start.sh" --pruefen
printf '%s\n' '' "$(t 'Fertig. „Live-Transkription“ und „Diktat“ stehen jetzt im Anwendungsmenü.' 'Done. “Live-Transkription” and “Diktat” are now in the application menu.')" \
  "$(t 'Der Programmordner darf nicht verschoben werden; sonst dieses Skript noch einmal starten.' 'Do not move the program folder; otherwise run this script again.')"
if [ "${XDG_SESSION_TYPE:-}" = wayland ]; then
  printf '%s\n' "$(t 'Wayland erkannt: Damit das Diktat selbst einfügt, siehe docs/linux.md, Abschnitt „Einfügen unter Wayland und X11“.' 'Wayland detected: for Dictation to paste by itself, see docs/linux.en.md, section “Pasting on Wayland and X11”.')"
fi
