#!/bin/sh
# Wayland: erlaubt dem Benutzer an diesem Rechner, eine virtuelle Tastatur anzulegen (/dev/uinput),
# damit das Diktat Strg+V senden kann. Das Programm selbst läuft weiter ohne root.
# Mitlesen von Tasten erlaubt das NICHT. Rückgängig: rechte-einfuegen.sh --entfernen
set -eu
data=${XDG_DATA_HOME:-"$HOME/.local/share"}
case "$data" in /*) ;; *) data="$HOME/.local/share" ;; esac
spr=${LOCALSTENO_SPRACHE:-}
[ -n "$spr" ] || spr=$(cat "$data/LocalSteno/sprache.txt" 2>/dev/null || true)
case "$spr" in de|en) ;; *) case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) spr=de ;; *) spr=en ;; esac ;; esac
t() { if [ "$spr" = de ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
regel=/etc/udev/rules.d/60-localsteno-uinput.rules
laden=/etc/modules-load.d/localsteno-uinput.conf
if [ "${1:-}" = --entfernen ]; then
  sudo rm -f "$regel" "$laden"
  sudo udevadm control --reload-rules
  printf '%s\n' "$(t 'Entfernt. Wirksam nach dem nächsten Neustart.' 'Removed. Takes effect after the next restart.')"
  exit 0
fi
printf '%s\n' "$(t 'Jedes Programm, das du startest, kann danach Tastendrücke erzeugen.' 'Every program you start can then generate keystrokes.')"
printf '%s ' "$(t 'Regel einrichten? [j/N]' 'Set up the rule? [y/N]')"; read -r a
case "$a" in j|J|ja|y|Y) ;; *) exit 0 ;; esac
printf '%s\n' 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee "$regel" >/dev/null
printf '%s\n' 'uinput' | sudo tee "$laden" >/dev/null
sudo modprobe uinput
sudo udevadm control --reload-rules
sudo udevadm trigger --name-match=uinput
sleep 1
if [ -w /dev/uinput ]; then printf '%s\n' "$(t 'Fertig, das Diktat kann jetzt einfügen.' 'Done, Dictation can paste now.')"
else printf '%s\n' "$(t 'Regel angelegt. Bitte einmal ab- und wieder anmelden.' 'Rule created. Please log out and in again once.')"; fi
