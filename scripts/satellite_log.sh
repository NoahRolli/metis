#!/usr/bin/env bash
# Why does the satellite not start playing its answer? Shows its live log for 90 seconds.
#
# Read-only. Shows warnings, errors, state changes and playback only; what was said and the
# tokens in the audio address are left out. Runs on the node with ESPHome, from the Mac:
#
#     ssh talos 'bash -s' < scripts/satellite_log.sh
#
# Optional argument: part of the configuration name (default: metis-1).
set -u
NAME="${1:-metis-1}"

box=$(docker ps --format '{{.Names}}' | grep -i esphome | head -1)
[ -n "$box" ] || { echo "No running ESPHome container found."; exit 1; }
conf=$(docker exec "$box" sh -c 'ls /config/*.yaml' </dev/null | grep -i -- "$NAME" | head -1)
if [ -z "$conf" ]; then
  echo "No configuration named *$NAME*. Available:"
  docker exec "$box" sh -c 'ls /config/*.yaml' </dev/null
  exit 1
fi

echo "Connecting to the satellite, please wait ..."
docker exec -e PYTHONUNBUFFERED=1 "$box" timeout 90 esphome logs "$conf" --device OTA </dev/null 2>&1 |
  sed -u -E 's/\x1b\[[0-9;]*m//g; s#(tts_proxy/)[^" ]+#\1...#g' |
  while IFS= read -r line; do
    case "$line" in *"State changed"*"STREAMING_RESPONSE to "*) answered=yes ;; esac
    case "$line" in
      *"Successful handshake"*) echo ">>> Connected. Say one light command now." ;;
      *"Speech recogni"* | *"Response: "* | *"Intent"* | *"message="*) ;;
      *"[C]["*) ;;
      *"[E]["* | *"[W]["* | *"State changed"* | *URL* | *imeout* | *nnounc* | *ERROR*) echo "$line" ;;
      *"[media_player"* | *"[speaker"* | *"[audio"* | *"[http"* | *"[resampler"* | *"[mixer"*) echo "$line" ;;
    esac
    case "$line" in
      *"State changed"*" to IDLE"*)
        [ "${answered:-}" = yes ] && echo ">>> That is enough. Press Ctrl-C and copy everything." ;;
    esac
  done
echo ">>> Done."
