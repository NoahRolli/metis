#!/usr/bin/env bash
# Sets up the web search for Metis. On the machine that runs Home Assistant:
#
#     bash install.sh
#
# Can be run again. Ends with a test of every search engine.
set -euo pipefail
cd "$(dirname "$0")"
URL="http://127.0.0.1:8888"

if [ ! -s .env ]; then
  (umask 077 && echo "SEARXNG_SECRET=$(openssl rand -hex 32)" >.env)
fi
chmod 644 settings.yml # the container reads it as its own user
docker compose up -d --force-recreate # reads settings.yml again
echo "Waiting for SearXNG ..."
for _ in $(seq 60); do
  curl -fs -m 3 "$URL/healthz" >/dev/null && ready=yes && break
  sleep 2
done
if [ "${ready:-}" != yes ]; then
  echo "SearXNG did not start within two minutes. To see why:"
  echo "  cd $(pwd) && docker compose run --rm searxng"
  exit 1
fi

ss -Hltn "sport = :8888" | awk '{print "Listening on", $4}'
python3 check.py
echo "Done."
