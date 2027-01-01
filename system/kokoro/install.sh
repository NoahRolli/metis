#!/usr/bin/env bash
# Sets up Kokoro on Thoth and lets only Home Assistant reach it. On Thoth:
#
#     bash install.sh <address of Home Assistant>
#
# Can be run again. Asks for the sudo password (firewall only).
set -euo pipefail
PORT=8880
HA="${1:-}"
[[ "$HA" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "Usage: bash install.sh <address of Home Assistant>"; exit 1; }
cd "$(dirname "$0")"

# Without an active firewall the port would be open to the whole network
sudo ufw status | grep -q '^Status: active' || { echo "UFW is not active, stopped."; exit 1; }
if ! docker ps --format '{{.Names}}' | grep -qx kokoro && ss -Hltn "sport = :$PORT" | grep -q .; then
  echo "Port $PORT is already in use, stopped."
  exit 1
fi
sudo ufw allow from "$HA" to any port "$PORT" proto tcp comment 'Kokoro for Home Assistant'
sudo ufw status verbose | grep -E '^Default' || true

docker compose up -d
echo "Waiting for Kokoro ..."
for _ in $(seq 90); do
  curl -fs -m 3 "http://127.0.0.1:$PORT/health" >/dev/null && ready=yes && break
  sleep 2
done
[ "${ready:-}" = yes ] || { echo "Kokoro did not start within three minutes."; exit 1; }

say() { # text -> seconds until the first and the last sound
  curl -fs -m 120 -o /dev/null -w '%{time_starttransfer} s until it starts, %{time_total} s in all\n' \
    -H 'Content-Type: application/json' "http://127.0.0.1:$PORT/v1/audio/speech" \
    -d "{\"model\":\"kokoro\",\"voice\":\"bf_emma\",\"response_format\":\"mp3\",\"stream\":true,\"input\":\"$1\"}"
}
say "Hello." >/dev/null # warm up
echo -n "Command: "; say "Turned on Alexandria."
echo -n "Story:   "; say "Daedalus was a brilliant inventor who built the labyrinth on the island of Crete. When the king refused to let him leave, he made wings of feathers and wax for himself and his son. Do not fly too close to the sun, he warned. But Icarus was young, and the sky was wide. Would you like to hear how it ends?"
echo "Done. Kokoro answers on port $PORT, for $HA only."
