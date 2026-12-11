#!/bin/bash
# Richtet den optionalen Mac-Sprecher-Nachlauf ein (diar_stdin + VBx-Offline-Modelle):
#   packaging/macos/diar/diar_stdin
#   packaging/macos/diar/modelle/speaker-diarization/  (nur CC-BY-4.0, ~21 MB)
# App.spec nimmt beides automatisch ins Buendel von Transkription.app auf, sobald es da ist.
# Der Ordner packaging/macos/diar/ liegt nicht im Git.
#
# Aufruf:
#   ./packaging/macos/diar_einrichten.sh --download
#     -> laedt einmalig die 24 VBx-Offline-Dateien (@df2625ac, ~21 MB) mit SHA-256-Pruefung
#        und baut diar_stdin (erfordert Swift 6.2 / Xcode 26, oder DIAR_STDIN_QUELLE=<Binary>).
#   DIAR_MODELLE_QUELLE=<Ordner mit speaker-diarization/> ./packaging/macos/diar_einrichten.sh
#     -> kopiert die 24 VBx-Offline-Dateien lokal und prueft ihre SHA-256-Summen.
#   Option --optional: fehlt Swift >= 6.2 (ohne DIAR_STDIN_QUELLE), sauber mit Exit 0 ueberspringen.
set -euo pipefail

spr="${LOCALSTENO_SPRACHE:-}"
[ -n "$spr" ] || spr="$(cat "$HOME/Library/Application Support/LocalSteno/sprache.txt" 2>/dev/null || true)"
case "$spr" in de|en) ;; *) case "$(defaults read -g AppleLanguages 2>/dev/null | sed -n 2p)" in *de*) spr=de ;; *) spr=en ;; esac ;; esac
t() { if [ "$spr" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
sag() { t "$1" "$2"; echo; }
fehler() { echo "$(t Abbruch: Aborted:) $1" >&2; exit 1; }

download=0
optional=0
while [ $# -gt 0 ]; do
  case "$1" in
    --download) download=1 ;;
    --optional) optional=1 ;;
    *) fehler "$(t "Unbekannte Option:" "Unknown option:") $1" ;;
  esac
  shift
done

[ "$(uname -s)" = Darwin ] || fehler "$(t "Dieses Skript ist für macOS." "This script is for macOS.")"
[ "$(uname -m)" = arm64 ] || fehler "$(t "Gebraucht wird ein Mac mit Apple-Chip." "A Mac with Apple silicon is needed.")"

SKRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SKRIPT_DIR"
ZIEL="$SKRIPT_DIR/diar"
SUMMEN="$SKRIPT_DIR/diar_vbx_sha256.txt"
REV="df2625ac79a7ac6b65ad868fee6d80f320da4232"
BASIS_URL="https://huggingface.co/FluidInference/speaker-diarization-coreml/resolve/${REV}"

[ -f "$SUMMEN" ] || fehler "$(t "Prüfsummendatei fehlt:" "Checksum file missing:") $SUMMEN"

swift_passt() {
  command -v swift >/dev/null 2>&1 || return 1
  local zeile haupt neben
  zeile="$(swift --version 2>/dev/null | sed -n 's/.*Swift version \([0-9][0-9]*\)\.\([0-9][0-9]*\).*/\1 \2/p' | head -n 1)"
  [ -n "$zeile" ] || return 1
  read -r haupt neben <<< "$zeile"
  [ "$haupt" -gt 6 ] || { [ "$haupt" -eq 6 ] && [ "$neben" -ge 2 ]; }
}

if [ -z "${DIAR_STDIN_QUELLE:-}" ] && ! swift_passt; then
  sag "Hinweis: Für den optionalen Sprecher-Nachlauf (diar_stdin) wird Swift 6.2 (Xcode 26) benötigt. Live-Sprechertrennung über sherpa-onnx bleibt voll funktionsfähig." \
      "Note: Optional post-meeting speaker reassignment (diar_stdin) requires Swift 6.2 (Xcode 26). Live speaker separation via sherpa-onnx remains fully available."
  if [ "$optional" -eq 1 ]; then
    exit 0
  fi
  exit 1
fi

if [ "$download" -eq 0 ] && [ -z "${DIAR_MODELLE_QUELLE:-}" ]; then
  fehler "$(t "Bitte --download angeben (einmalig ~21 MB VBx-Offline-Modelle, CC-BY-4.0) oder DIAR_MODELLE_QUELLE=<Ordner mit speaker-diarization/> setzen." \
              "Please pass --download (one-time ~21 MB VBx-Offline models, CC-BY-4.0) or set DIAR_MODELLE_QUELLE=<folder containing speaker-diarization/>.")"
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/localsteno-diar.XXXXXX")"
aufraeumen() { rm -rf "$TMP_DIR"; }
trap aufraeumen EXIT

# 1) VBx-Offline-Gewichte (ausschliesslich die 24 CC-BY-4.0-Dateien aus diar_vbx_sha256.txt)
STAGING="$TMP_DIR/speaker-diarization"
mkdir -p "$STAGING"

if [ -n "${DIAR_MODELLE_QUELLE:-}" ]; then
  QUELLE_SD="$DIAR_MODELLE_QUELLE/speaker-diarization"
  [ -d "$QUELLE_SD" ] || fehler "$(t "Ordner fehlt:" "Folder missing:") $QUELLE_SD"
  sag "1/3 VBx-Offline-Modelle lokal kopieren …" "1/3 Copying local VBx-Offline models …"
  while IFS= read -r zeile; do
    [ -n "$zeile" ] || continue
    rel="${zeile#*  }"
    [ -f "$QUELLE_SD/$rel" ] || fehler "$(t "Modelldatei fehlt:" "Model file missing:") $QUELLE_SD/$rel"
    mkdir -p "$STAGING/$(dirname "$rel")"
    cp -f "$QUELLE_SD/$rel" "$STAGING/$rel"
  done < "$SUMMEN"
else
  command -v curl >/dev/null 2>&1 || fehler "$(t "curl fehlt." "curl is missing.")"
  sag "1/3 VBx-Offline-Modelle laden (~21 MB, Revision ${REV:0:8}, CC-BY-4.0) …" \
      "1/3 Downloading VBx-Offline models (~21 MB, revision ${REV:0:8}, CC-BY-4.0) …"
  while IFS= read -r zeile; do
    [ -n "$zeile" ] || continue
    rel="${zeile#*  }"
    mkdir -p "$STAGING/$(dirname "$rel")"
    curl -fsSL --retry 3 --retry-delay 2 "${BASIS_URL}/${rel}" -o "$STAGING/$rel"
  done < "$SUMMEN"
fi

sag "Prüfe SHA-256 aller 24 Modelldateien …" "Verifying SHA-256 of all 24 model files …"
(cd "$STAGING" && shasum -a 256 -c "$SUMMEN" >/dev/null) || fehler "$(t "SHA-256-Prüfung der VBx-Modelle fehlgeschlagen." "SHA-256 verification of the VBx models failed.")"

# 2) Helfer diar_stdin bereitstellen oder bauen
mkdir -p "$ZIEL/modelle"
if [ -n "${DIAR_STDIN_QUELLE:-}" ]; then
  [ -f "$DIAR_STDIN_QUELLE" ] || fehler "$(t "Helfer fehlt:" "Helper missing:") $DIAR_STDIN_QUELLE"
  sag "2/3 Helfer diar_stdin übernehmen …" "2/3 Copying diar_stdin helper …"
  cp -f "$DIAR_STDIN_QUELLE" "$ZIEL/diar_stdin"
else
  sag "2/3 Helfer diar_stdin bauen (Swift 6.2, FluidAudio @ee78635) …" \
      "2/3 Building diar_stdin helper (Swift 6.2, FluidAudio @ee78635) …"
  (cd "$SKRIPT_DIR/diar_stdin" && swift build -c release)
  cp -f "$SKRIPT_DIR/diar_stdin/.build/release/diar_stdin" "$ZIEL/diar_stdin"
fi
chmod 755 "$ZIEL/diar_stdin"

rm -rf "$ZIEL/modelle/speaker-diarization"
mv "$STAGING" "$ZIEL/modelle/speaker-diarization"
printf '%s\n' "$REV" > "$ZIEL/modelle/speaker-diarization/.fluidaudio-revision"

# 3) Rauchtest: 1 s Stille als s16le ueber stdin. Modelle muessen rein offline laden;
#    erwartet rc 0 oder "noSpeechDetected" (Stille). Alles andere ist ein Fehler.
sag "3/3 Rauchtest (1 s Stille über stdin, rein offline) …" "3/3 Smoke test (1 s silence via stdin, strictly offline) …"
RAUCH="$(head -c 32000 /dev/zero | "$ZIEL/diar_stdin" --modus offline --format s16 --sprecher 0 --modelle "$ZIEL/modelle" 2>&1 >/dev/null || true)"
if printf '%s' "$RAUCH" | grep -qiE 'error|fehl' && ! printf '%s' "$RAUCH" | grep -q 'noSpeechDetected'; then
  echo "$(t "Rauchtest diar_stdin fehlgeschlagen:" "diar_stdin smoke test failed:")" >&2
  printf '%s\n' "$RAUCH" | tail -n 5 >&2
  exit 1
fi

GROESSE="$(du -sh "$ZIEL" | cut -f1)"
echo "$(t "diar_stdin und VBx-Offline-Modelle bereit:" "diar_stdin and VBx-Offline models ready:") $GROESSE"
