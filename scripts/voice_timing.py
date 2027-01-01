"""Where the time goes between an answer and "listening again".

Reads the state history of Home Assistant (read-only): satellite, follow-up switch and
Orpheus. Only states and times, never what was said. Runs inside the container, from the Mac:

    ssh talos 'docker exec -i homeassistant python3 - 15' < scripts/voice_timing.py

The number is how many minutes to look back.
"""

import sqlite3
import sys
import time

DB = "/config/home-assistant_v2.db"
ORPHEUS = "media_player.orpheus"
QUERY = """
SELECT m.entity_id, s.state, COALESCE(s.last_changed_ts, s.last_updated_ts) AS ts
FROM states s JOIN states_meta m ON m.metadata_id = s.metadata_id
WHERE s.last_updated_ts > ?
  AND (m.entity_id LIKE 'assist_satellite.%' OR m.entity_id LIKE 'switch.%\\_follow\\_up' ESCAPE '\\'
       OR m.entity_id = ?)
ORDER BY s.last_updated_ts
"""


def label(entity: str) -> str:
    if entity == ORPHEUS:
        return "Orpheus"
    return "satellite" if entity.startswith("assist_satellite.") else "follow-up"


def changes(rows):
    """Drops rows where only an attribute changed."""
    last = {}
    for entity, state, ts in rows:
        if last.get(entity) != state:
            last[entity] = state
            yield ts, label(entity), state


def main() -> None:
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 15
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    events = list(changes(db.execute(QUERY, (time.time() - minutes * 60, ORPHEUS))))
    if not events:
        return print("No events. Give a command first, then run this again.")
    start = previous = None
    for ts, who, state in events:
        if start is None or ts - previous > 20:  # a new conversation
            start = ts
            print(f"\n--- {time.strftime('%H:%M:%S', time.localtime(ts))} (UTC offset {time.strftime('%z')})")
        print(f"{ts - start:7.2f} s  {who:<10} {state}")
        previous = ts
    print("\nWait after each answer (responding -> listening again):")
    answered = None
    for ts, who, state in events:
        if who == "satellite" and state == "responding":
            answered = ts
        elif who == "satellite" and state == "listening" and answered is not None:
            if ts - answered < 60:
                quiet = [t for t, w, s in events if w == "Orpheus" and s != "playing" and answered < t < ts]
                extra = f", {ts - quiet[-1]:.1f} s after Orpheus stopped" if quiet else ", Orpheus never reported a stop"
                print(f"  {ts - answered:5.1f} s{extra}")
            answered = None


main()
