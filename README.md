# Metis

A voice assistant for my flat that runs entirely on my own hardware. It hears
its name, understands a command, carries it out through Home Assistant and asks
back when it is not sure.

![Metis on the wall panel in my flat](docs/images/panel.jpg)

Speech recognition makes mistakes, above all with names. Metis therefore does
not trust the transcript: a correction service compares it with the devices and
actions that really exist. A language model is only asked when I want it.

On 78 real voice commands this raised the hit rate from 84.6 % to 93.6 %, and to
97.4 % including the cases where Metis asks back. The measurements come from my
university project [metis_logos](https://github.com/NoahRolli/metis_logos_showcase).

## How a command travels

```text
"Metis, turn on the library"
        │
        ▼
Voice satellite ──► Whisper ──► Metis ──► Home Assistant ──► lights, scenes, music
(wake word)        (speech      │
                    to text)    ├─► unclear: asks back
                                └─► not a command: asks to repeat it

"ask Thoth ..." or "start call" ──► language model (Ollama)
```

| Confidence | What happens |
|---|---|
| 0.6 or more | The command is carried out |
| 0.35 to 0.6 | Metis asks, with up to three suggestions |
| below 0.35 | Not treated as a device command |

## Ears and voice

| Part | Role | Status |
|---|---|---|
| 2 × Home Assistant Voice PE | Microphones in the living room and bedroom | In use |
| Orpheus | Self-built audio streamer: speaks the answers and plays music | In use |
| 2 × Seeed ReSpeaker XVF3800 | Microphone arrays for the kitchen and living room | Planned |

**Wake word:** the living room device listens for "Metis", a wake word I trained
myself with microWakeWord.

**Orpheus** gives an old Philips stereo a network connection. I soldered an ESP32
to a UDA1334A audio converter (DAC), which feeds the AUX input of the stereo. It
runs Squeezelite-ESP32 and is controlled through Music Assistant. Metis answers
from the living room through these speakers instead of the small one in the
microphone, and music pauses while it speaks.

**Voice:** Kokoro speaks, with a choice of voices, volume and speed in Home
Assistant. If it is not available, Piper takes over.

```text
Metis answer ──► Home Assistant ──► Orpheus (ESP32 + DAC) ──► AUX ──► stereo speakers
```

Once the XVF3800 arrive, the two Voice PE move to the bedroom and the hallway.

## What it can do

- Switch and dim single lamps, groups and whole rooms
- Keep listening after an answer, so a conversation needs the name only once
- Hold a longer conversation after "start call": questions go to the language
  model, commands still work in between, "thank you" ends it
- Stop a long answer when it hears its name, carry out a command and then go on
  with the story where it stopped
- Search the web when asked to ("search the web for ..."). Misheard search words
  are repaired first, then the answer says what was searched
- Open apps on the wall panel, turn its screen off and show there whether it is
  listening, thinking or speaking
- Pass commands on to my robot arm [Skylla](https://github.com/NoahRolli/skylla)
- Move the camera in Daedalus, the 3D model of the flat
- Mute all microphones by voice
- Learn from corrected mistakes: transcripts and answers can be rated and fixed in a journal
- Ignore commands that Whisper invents from a murmur, by checking how long someone really spoke

The journal shows what was heard, what Metis did and what was meant (invented sample data):

![Metis journal with sample commands](docs/images/journal.png)

## Privacy

- Speech recognition, speech output and the language model run at home.
- Only a web search leaves the flat, and only when I ask for one. My own SearXNG
  passes the search words to a search engine (Google, or Bing if it fails). The
  answer is written at home.
- The Home Assistant log contains what was said only while debugging is switched on.
- The journal is stored encrypted on my own server. Sentences that start with
  "private", "secret", "diary" or "journal" are never sent to it.
- Recordings pass through a RAM disk and never touch the SD card.

## Project structure

```text
app/             Correction service (FastAPI): transcript in, command out
homeassistant/   Home Assistant integration: conversation, calls, voice, web search, panel, journal
firmware/        ESPHome configuration of the voice satellite
system/          Services for recordings, exact transcripts, speech output and web search
scripts/         Wake word samples, flashing and timing the satellite, comparing voices
tests/           Tests for the correction service and the integration
```

It runs on a Raspberry Pi 5 (Home Assistant) and a separate machine for Whisper,
Kokoro and Ollama. The whole setup is described in
[server-docs](https://github.com/nous-infra/server-docs).

## Run the correction service

```bash
git clone https://github.com/NoahRolli/metis.git
cd metis
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
uvicorn app.main:app --reload
```

```bash
curl -X POST http://127.0.0.1:8000/correct \
  -H "Content-Type: application/json" \
  -d '{"text": "turn on the library"}'
```

The device names in `app/vocabulary.py` belong to my flat.

## Copyright

© 2026 Noah Rolli. All rights reserved. The code is public so that you can read
it. Please ask me before you copy, change or use it.
