#!/bin/bash
# Sets up Metis recordings on Talos: RAM disk for HA, mover service.
# Run: sudo bash install-audio.sh [thoth-ip]   (with IP: exact transcript by the large Whisper on port 10301)
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Please run with sudo"; exit 1; }
CFG=/mnt/ha-data/homeassistant/config
REC=$CFG/assist_rec
SRC=$(cd "$(dirname "$0")" && pwd)

# RAM disk inside the HA config folder: recordings never touch the SD card
mkdir -p "$REC"
grep -q " $REC " /etc/fstab || echo "tmpfs $REC tmpfs size=64m,mode=0700,uid=0,gid=0,noexec,nosuid,nodev 0 0" >> /etc/fstab
mountpoint -q "$REC" || mount "$REC"

# Home Assistant: write each voice request as WAV there
cat > "$CFG/packages/metis_audio.yaml" <<'YAML'
# Metis: record voice requests for feedback. RAM disk only; moved to the tresor every minute.
assist_pipeline:
  debug_recording_dir: /config/assist_rec
YAML

# Large Whisper on Thoth for the exact transcript (optional)
install -d -m 755 /etc/metis
if [ -n "${1:-}" ]; then echo "HQ_STT=$1:10301" > /etc/metis/audio.env; chmod 644 /etc/metis/audio.env; fi

install -d -m 755 /opt/metis/system
install -m 644 "$SRC/audio_push.py" "$SRC/exact.py" /opt/metis/system/
install -m 644 "$SRC/metis-audio.service" "$SRC/metis-audio.timer" \
  "$SRC/metis-exact.service" "$SRC/metis-exact.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now metis-audio.timer metis-exact.timer

# HA must restart to see the RAM disk and the new setting
docker restart homeassistant >/dev/null
echo "Done. RAM disk:"; df -h "$REC" | tail -1
