#!/usr/bin/env bash
# Checks, builds and installs the satellite's firmware (firmware/) over Wi-Fi. On the Mac:
#
#     bash scripts/flash_satellite.sh
#
# Nothing changes before the question at the end of the check. The previous configuration stays
# next to the new one as a backup. Keys, passwords and addresses are never printed.
set -euo pipefail
HOST="${HOST:-talos}"
MAIN="metis-1.yaml"                              # includes the other files
PARTS="metis/speech.yaml metis/watchdog.yaml"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="/config/backup-metis-$STAMP"
CHECK="/config/.metis-check"                     # copy for the check, next to secrets.yaml
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
on() { ssh -o ServerAliveInterval=30 "$HOST" "$@"; }
hide() { sed -E 's/^([[:space:]]*-?[[:space:]]*[a-z_]*(key|password|ssid|address|token|_ip)):.*/\1: (hidden)/'; }
# Is the installed file one that Git knows? Then nothing that exists only on the host gets lost.
known() {
  cmp -s "$TMP/installed" "$REPO/firmware/$1" && return 0
  local c
  for c in $(git -C "$REPO" log --format=%h -- "firmware/$1"); do
    git -C "$REPO" show "$c:firmware/$1" 2>/dev/null | cmp -s "$TMP/installed" - && return 0
  done
  return 1
}

BOX="$(on "docker ps --format '{{.Names}}'" </dev/null | grep -i esphome | head -1 || true)"
[ -n "$BOX" ] || { echo "No running ESPHome container on $HOST."; exit 1; }

echo "1/4 Comparing with the installed configuration"
for f in $MAIN $PARTS; do
  if on "docker exec $BOX cat /config/$f" </dev/null >"$TMP/installed" 2>/dev/null; then
    if ! known "$f"; then
      # Changed on the host, or installed from here before it was committed
      echo "$f on $HOST is a version that Git does not know. Lines only there would be lost:"
      diff <(hide <"$TMP/installed") <(hide <"$REPO/firmware/$f") | grep '^<' | head -40 || true
      printf 'Replace it anyway? A backup is kept. (yes/no) '
      read -r answer
      [ "$answer" = yes ] || { echo "Stopped, nothing was changed."; exit 1; }
    fi
  elif [ "$f" = "$MAIN" ]; then
    echo "No $MAIN in the ESPHome container."
    exit 1
  fi
done

echo "2/4 Checking the new configuration"
on "docker exec $BOX esphome version" </dev/null
on "docker exec $BOX mkdir -p $CHECK" </dev/null
for f in $PARTS; do
  on "docker exec -i $BOX sh -c 'cat > $CHECK/$(basename "$f")'" <"$REPO/firmware/$f"
done
sed 's#!include metis/#!include .metis-check/#' "$REPO/firmware/$MAIN" >"$TMP/check.yaml"
on "docker exec -i $BOX sh -c 'cat > $CHECK.yaml'" <"$TMP/check.yaml"
ok=yes
on "docker exec $BOX esphome config $CHECK.yaml" </dev/null >"$TMP/check" 2>&1 || ok=no
on "docker exec $BOX rm -rf $CHECK $CHECK.yaml" </dev/null
if [ "$ok" = no ]; then
  # The full output repeats the configuration: show only the messages around the fault
  grep -iE 'error|invalid|not a valid|required|failed|not find|\[source' "$TMP/check" | hide | head -20 || true
  echo "Stopped, nothing was changed."
  exit 1
fi
echo "Configuration is valid."

printf 'Build and install it on the satellite now? (yes/no) '
read -r answer
[ "$answer" = yes ] || { echo "Stopped, nothing was changed."; exit 0; }

echo "3/4 Building, this can take several minutes"
on "docker exec $BOX sh -c 'mkdir -p $BACKUP /config/metis && cp -p /config/$MAIN $BACKUP/ && cp -rp /config/metis $BACKUP/'" </dev/null
for f in $PARTS $MAIN; do
  on "docker exec -i $BOX sh -c 'cat > /config/$f'" <"$REPO/firmware/$f"
done
if ! on "docker exec $BOX esphome compile /config/$MAIN" </dev/null >"$TMP/build" 2>&1; then
  on "docker exec $BOX sh -c 'cp -p $BACKUP/$MAIN /config/ && cp -rp $BACKUP/metis /config/'" </dev/null
  grep -iE 'error|failed' "$TMP/build" | head -20 || true
  echo "Build failed. The satellite is unchanged and the old configuration is back."
  exit 1
fi
grep -E '^(RAM|Flash):' "$TMP/build" || true

echo "4/4 Installing over Wi-Fi"
on "docker exec $BOX esphome upload /config/$MAIN --device OTA" </dev/null 2>&1 | hide | tail -5
echo "Done. The satellite restarts now, give it a minute."
