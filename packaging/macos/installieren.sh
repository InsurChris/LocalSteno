#!/bin/bash
# Baut Transkription.app und Diktat.app auf diesem Mac und legt sie nach ~/Applications.
# Optionen: --nur-umgebung (nur Python-Pakete, keine Apps), --ziel ORDNER,
#           --mit-diar (richtet optional den Mac-Sprecher-Nachlauf diar_stdin ein, erfordert Swift 6.2)
# LOCALSTENO_SIGNATUR="Name" signiert mit einem eigenen Zertifikat statt ad hoc.
set -euo pipefail
spr="${LOCALSTENO_SPRACHE:-}"
[ -n "$spr" ] || spr="$(cat "$HOME/Library/Application Support/LocalSteno/sprache.txt" 2>/dev/null || true)"
case "$spr" in de|en) ;; *) case "$(defaults read -g AppleLanguages 2>/dev/null | sed -n 2p)" in *de*) spr=de ;; *) spr=en ;; esac ;; esac
t() { if [ "$spr" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
sag() { t "$1" "$2"; echo; }
fehler() { echo "$(t Abbruch: Aborted:) $1" >&2; exit 1; }
nur_umgebung=0; mit_diar="${LOCALSTENO_MIT_DIAR:-0}"; ziel="$HOME/Applications"
while [ $# -gt 0 ]; do
  case "$1" in
    --nur-umgebung) nur_umgebung=1 ;;
    --mit-diar) mit_diar=1 ;;
    --ziel) shift; ziel="${1:?$(t "Ordner fehlt" "folder missing")}" ;;
    *) fehler "$(t "Unbekannte Option:" "Unknown option:") $1" ;;
  esac
  shift
done
[ "$(uname -s)" = Darwin ] || fehler "$(t "Dieses Skript ist für macOS." "This script is for macOS.")"
[ "$(uname -m)" = arm64 ] || fehler "$(t "Gebraucht wird ein Mac mit Apple-Chip." "A Mac with Apple silicon is needed.")"
IFS=. read -r haupt neben _ <<< "$(sw_vers -productVersion).0"
[ "$haupt" -gt 14 ] || { [ "$haupt" -eq 14 ] && [ "$neben" -ge 2 ]; } || fehler "$(t "Gebraucht wird macOS 14.2 oder neuer." "macOS 14.2 or later is needed.")"

root="$(cd "$(dirname "$0")/../.." && pwd)"
venv="$HOME/Library/Application Support/LocalSteno/venv"
sag "1/4 Python-Umgebung" "1/4 Python environment"
python=""
for k in python3.12 python3.13 python3.11 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13; do
  if command -v "$k" >/dev/null 2>&1 && "$k" -c 'import sys; raise SystemExit(not (3,11)<=sys.version_info[:2]<=(3,13))' 2>/dev/null; then python="$k"; break; fi
done
[ -n "$python" ] || fehler "$(t "Python 3.11 bis 3.13 fehlt. Zum Beispiel von https://www.python.org/downloads/macos/ installieren." "Python 3.11 to 3.13 is missing. Install it for example from https://www.python.org/downloads/macos/.")"
mkdir -p "$(dirname "$venv")"
"$python" -m venv "$venv"
"$venv/bin/python" -m pip install --upgrade pip
"$venv/bin/python" -m pip install -r "$root/requirements-macos.txt"
TRANSKRIPT_STARTWEICHE=1 "$venv/bin/python" "$root/pruefen.py"
[ "$nur_umgebung" -eq 0 ] || { sag "Umgebung fertig, keine Apps gebaut." "Environment ready, no apps built."; exit 0; }

sag "2/4 Symbole" "2/4 Icons"
"$venv/bin/python" -m pip install "PyInstaller>=6.10,<7"
bau="$root/packaging/macos/build"
"$venv/bin/python" "$root/packaging/symbole.py" "$bau" >/dev/null
for n in Transkription Diktat; do
  satz="$bau/$n.iconset"; mkdir -p "$satz"
  for g in 16 32 128 256 512; do
    sips -z $g $g "$bau/$n.png" --out "$satz/icon_${g}x${g}.png" >/dev/null
    sips -z $((g*2)) $((g*2)) "$bau/$n.png" --out "$satz/icon_${g}x${g}@2x.png" >/dev/null
  done
  iconutil -c icns "$satz" -o "$bau/$n.icns"
done

sag "3/4 Apps bauen (einige Minuten)" "3/4 Building apps (a few minutes)"
diar_ordner="$root/packaging/macos/diar"
if [ ! -x "$diar_ordner/diar_stdin" ] || [ ! -d "$diar_ordner/modelle/speaker-diarization" ]; then
  if [ "$mit_diar" = "1" ]; then
    "$root/packaging/macos/diar_einrichten.sh" --download --optional
  else
    sag "Hinweis: Ohne optionalen Sprecher-Nachlauf (diar_stdin) gebaut; Live-Sprechertrennung (sherpa-onnx) läuft regulär. Nachrüsten (erfordert Swift 6.2 / Xcode 26): ./packaging/macos/diar_einrichten.sh --download" \
        "Note: Building without optional post-meeting speaker reassignment (diar_stdin); live speaker separation (sherpa-onnx) works as usual. To enable later (requires Swift 6.2 / Xcode 26): ./packaging/macos/diar_einrichten.sh --download"
  fi
fi
signatur="${LOCALSTENO_SIGNATUR:--}"
for n in Transkription Diktat; do
  LOCALSTENO_APP=$n "$venv/bin/python" -m PyInstaller --noconfirm --clean --log-level ERROR \
    --distpath "$bau/dist" --workpath "$bau/arbeit" "$root/packaging/macos/App.spec"
  codesign --force --deep --sign "$signatur" "$bau/dist/$n.app"
  codesign --verify --deep --strict "$bau/dist/$n.app"
  diar_bin="$bau/dist/$n.app/Contents/Frameworks/diar/diar_stdin"
  if [ -f "$diar_bin" ]; then
    codesign --verify --strict "$diar_bin"
  fi
done

echo "$(t "4/4 Apps ablegen:" "4/4 Placing apps:") $ziel"
mkdir -p "$ziel"
for n in Transkription Diktat; do
  if [ -e "$ziel/$n.app" ]; then
    kennung="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$ziel/$n.app/Contents/Info.plist" 2>/dev/null || true)"
    case "$kennung" in
      io.github.localsteno.*) mkdir -p "$HOME/.Trash"; mv "$ziel/$n.app" "$HOME/.Trash/$n-$(date +%Y%m%d-%H%M%S).app" ;;
      *) fehler "$ziel/$n.app $(t "gehört zu einem anderen Programm. Bitte mit --ziel einen anderen Ordner wählen." "belongs to another program. Please choose another folder with --ziel.")" ;;
    esac
  fi
  ditto "$bau/dist/$n.app" "$ziel/$n.app"
done
sag "Fertig. Beim ersten Start fragt macOS nach Mikrofon und weiteren Freigaben, siehe docs/macos.md." "Done. At first start macOS asks for the microphone and other permissions, see docs/macos.en.md."
[ "$signatur" != "-" ] || sag "Ad hoc signiert: Nach einem Neubau fragt macOS die Freigaben erneut ab." "Signed ad hoc: after a rebuild macOS asks for the permissions again."
