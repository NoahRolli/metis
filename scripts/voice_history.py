"""Was the satellite always this slow after an answer, and which addresses are involved?

Read-only. Prints how long each satellite stays "responding" (the microphone is closed until
then), how long Orpheus really spoke, and the addresses Home Assistant and the satellite use.
Never prints what was said, nor keys or passwords. Runs inside the container, from the Mac:

    ssh talos 'docker exec -i homeassistant python3 - 10' < scripts/voice_history.py

The number is how many days to look back.
"""

import json
import socket
import sqlite3
import statistics
import sys
import time

DB = "/config/home-assistant_v2.db"
STORAGE = "/config/.storage/"
ORPHEUS = "media_player.orpheus"
QUERY = """
SELECT m.entity_id, s.state, COALESCE(s.last_changed_ts, s.last_updated_ts) AS ts
FROM states s JOIN states_meta m ON m.metadata_id = s.metadata_id
WHERE s.last_updated_ts > ? AND (m.entity_id LIKE 'assist_satellite.%' OR m.entity_id = ?)
ORDER BY s.last_updated_ts
"""


def answers(rows):
    """(start, seconds responding, seconds until Orpheus stopped or None) per answer."""
    since, playing, last = {}, None, {}
    for entity, state, ts in rows:
        if last.get(entity) == state:
            continue
        last[entity] = state
        if entity == ORPHEUS:
            if state == "playing":
                playing = "yes"
            elif playing == "yes":
                playing = ts
        elif state == "responding":
            since[entity], playing = ts, None
        elif entity in since:
            start = since.pop(entity)
            yield start, ts - start, playing - start if isinstance(playing, float) else None


def addresses() -> None:
    with open(STORAGE + "core.config") as f:
        core = json.load(f)["data"]
    print("Home Assistant internal URL:", core.get("internal_url") or "automatic")
    print("Home Assistant external URL:", core.get("external_url") or "none")
    with open(STORAGE + "core.config_entries") as f:
        entries = json.load(f)["data"]["entries"]
    for entry in entries:
        if entry["domain"] == "esphome":
            print(f"Satellite {entry['title']}: {entry['data'].get('host')}")


def own_address() -> None:
    """With an "automatic" URL, Home Assistant hands out the address it found when it started."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("8.8.8.8", 80))  # UDP: nothing is sent, this only asks for the route
        print("Home Assistant's own address now:", s.getsockname()[0])
    try:
        import ifaddr
        from homeassistant.const import __version__
    except ImportError:
        return
    found = [f"{a.nice_name}={ip.ip}" for a in ifaddr.get_adapters() for ip in a.ips if ip.is_IPv4]
    print("All its addresses:", ", ".join(found))
    print("Home Assistant version:", __version__)


def turning_point(db, found) -> None:
    """The first slow answers, next to the starts of Home Assistant around them."""
    slow = [start for start, busy, _ in found if 14 < busy < 16]
    if not slow:
        return
    stamp = lambda ts: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    before = [s for s, busy, _ in found if s < slow[min(2, len(slow) - 1)] and busy <= 14]
    print("Last quick answer before that:", stamp(before[-1]) if before else "none")
    print("First slow answers:", ", ".join(stamp(s) for s in slow[:4]))
    print("Home Assistant starts (UTC) in the two days before and after:")
    for start, in db.execute(
        "SELECT start FROM recorder_runs WHERE start BETWEEN datetime(?, 'unixepoch') "
        "AND datetime(?, 'unixepoch') ORDER BY start", (slow[0] - 172800, slow[0] + 172800)):
        print("  ", str(start)[:19])


def main() -> None:
    days = float(sys.argv[1]) if len(sys.argv) > 1 else 10
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    found = list(answers(db.execute(QUERY, (time.time() - days * 86400, ORPHEUS))))
    by_day = {}
    for start, busy, _ in found:
        by_day.setdefault(time.strftime("%Y-%m-%d", time.localtime(start)), []).append(busy)
    print("Seconds the satellite stays busy after an answer starts:")
    for day, values in by_day.items():
        slow = sum(14 < v < 16 for v in values)
        print(f"  {day}: {len(values):3} answers, median {statistics.median(values):5.1f}, "
              f"shortest {min(values):5.1f}, about 15 s: {slow}")
    turning_point(db, found)
    addresses()
    own_address()


main()
