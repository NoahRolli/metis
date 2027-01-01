#!/usr/bin/env bash
# Checks, builds and installs firmware/metis-1.yaml on the satellite over Wi-Fi. On the Mac:
#
#     bash scripts/flash_satellite.sh
#
# Nothing changes before the question at the end of the check. The previous configuration stays
# next to the new one as a backup. Keys, passwords and addresses are never printed.
set -euo pipefail
HOST="${HOST:-talos}"
NAME="metis-1"
NEW="$(cd "$(dirname "$0")/.." && pwd)/firmware/$NAME.yaml"
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
on() { ssh -o ServerAliveInterval=30 "$HOST" "$@"; }
hide() { sed -E 's/^([[:space:]]*-?[[:space:]]*[a-z_]*(key|password|ssid|address|token|_ip)):.*/\1: (hidden)/'; }

BOX="$(on "docker ps --format '{{.Names}}'" </dev/null | grep -i esphome | head -1 || true)"
[ -n "$BOX" ] || { echo "No running ESPHome container on $HOST."; exit 1; }
OLD="$(on "docker exec $BOX sh -c 'ls /config/*.yaml'" </dev/null | grep -- "$NAME" | head -1 || true)"
[ -n "$OLD" ] || { echo "No $NAME configuration in the ESPHome container."; exit 1; }
CHECK="/config/.$NAME-check.yaml"

echo "1/4 Comparing with the installed configuration"
on "docker exec $BOX cat $OLD" </dev/null | hide >"$TMP/old"
hide <"$NEW" >"$TMP/new"
diff "$TMP/old" "$TMP/new" | grep '^<' >"$TMP/lost" || true
if [ -s "$TMP/lost" ]; then
  echo "These lines exist only on $HOST and would be lost:"
  cat "$TMP/lost"
  echo "Stopped, nothing was changed."
  exit 1
fi

echo "2/4 Checking the new configuration"
on "docker exec $BOX esphome version" </dev/null
on "docker exec -i $BOX sh -c 'cat > $CHECK'" <"$NEW"
ok=yes
on "docker exec $BOX esphome config $CHECK" </dev/null >"$TMP/check" 2>&1 || ok=no
on "docker exec $BOX rm -f $CHECK" </dev/null
if [ "$ok" = no ]; then
  # The full output repeats the configuration: show only the messages around the fault
  grep -iE 'error|invalid|not a valid|required|failed|\[source' "$TMP/check" | hide | head -20 || true
  echo "Stopped, nothing was changed."
  exit 1
fi
echo "Configuration is valid."

printf 'Build and install it on the satellite now? (yes/no) '
read -r answer
[ "$answer" = yes ] || { echo "Stopped, nothing was changed."; exit 0; }

echo "3/4 Building, this can take several minutes"
BACKUP="${OLD%.yaml}.backup-$STAMP"
on "docker exec $BOX cp -p $OLD $BACKUP" </dev/null
on "docker exec -i $BOX sh -c 'cat > $OLD'" <"$NEW"
if ! on "docker exec $BOX esphome compile $OLD" </dev/null >"$TMP/build" 2>&1; then
  on "docker exec $BOX cp -p $BACKUP $OLD" </dev/null
  grep -iE 'error|failed' "$TMP/build" | head -20 || true
  echo "Build failed. The satellite is unchanged and the old configuration is back."
  exit 1
fi
grep -E '^(RAM|Flash):' "$TMP/build" || true

echo "4/4 Installing over Wi-Fi"
on "docker exec $BOX esphome upload $OLD --device OTA" </dev/null 2>&1 | hide | tail -5
echo "Done. The satellite restarts now, give it a minute."
