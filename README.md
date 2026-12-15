# Metis

Local-first voice assistant for the home. Speech is recognised locally,
corrected into a valid smart home command and executed by Home Assistant.
Private data never leaves the house.

## Architecture

```text
Voice PE / XVF3800 ──► Whisper (Thoth) ──► metis /correct ──► Home Assistant (Talos)
                                               │                    │
                                               └── unclear: ask back └─► Zigbee2MQTT / Hue
Longer tasks ──► Ollama gemma4:26b (Thoth)
```

| Node   | Role |
|--------|------|
| Talos  | Raspberry Pi 5 – Home Assistant (Docker), Mosquitto, Zigbee2MQTT, Music Assistant |
| Thoth  | Whisper, Piper, Ollama |
| Olymp  | Development, later Kedalion |

## Correction service

FastAPI service: transcript in, command as JSON out.

- Confidence ≥ 0.6 → command
- 0.35 – 0.6 → clarification with up to three candidates
- below → no command

Measured on 78 real transcripts (FHNW project
[metis_logos](https://github.com/NoahRolli/metis_logos_showcase)): 84.6 % → 93.6 %,
97.4 % with clarification. Ready for daily use through
the Home Assistant integration.

## Project structure

```text
app/
├── main.py            # wiring only, no logic
├── config.py          # settings from environment / .env
├── vocabulary.py      # devices, groups and aliases
├── api/
│   ├── routes.py      # HTTP endpoints
│   └── schemas.py     # request/response models
└── corrector/
    ├── base.py        # shared interface and result types
    ├── factory.py     # chooses the backend
    ├── matching.py    # normalisation and similarity
    └── rules.py       # rule based corrector
tests/
```

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
uvicorn app.main:app --reload
```

## Rules

- No logic in `main.py`.
- Files stay short: 300 lines at most (checked in CI).
- Secrets only in `.env`, never in the repo.
- Real transcripts and diary entries stay local (`data/` is ignored) and
  are never logged; the API logs result metadata only.
- Container runs without root.
