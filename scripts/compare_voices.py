"""Lets you hear Metis' current voice next to more natural ones, and measures how fast they are.

Starts Kokoro in a temporary container on Thoth, reachable only from Thoth itself, speaks the
same text with every voice and removes the container again. Piper is only used, never changed.
The sound files go to the Mac as a tar archive, messages to the terminal. From the Mac:

    mkdir -p ~/Downloads/metis-voices && ssh thoth 'python3 -' < scripts/compare_voices.py \\
      | tar -xf - -C ~/Downloads/metis-voices
"""

import io
import json
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import wave

IMAGE = "ghcr.io/remsky/kokoro-fastapi-cpu:v0.9.0"  # models are part of the image
NAME = "metis-voice-test"
PORT = 18880
KOKORO = f"http://127.0.0.1:{PORT}"
PIPER = ("127.0.0.1", 10200)
PIPER_VOICES = {"today-jenny": "en_GB-jenny_dioco-medium", "piper-alan": "en_GB-alan-medium"}
KOKORO_VOICES = ["bf_emma", "bf_isabella", "bm_george", "bm_fable"]
SHORT = "Turned on Alexandria."
LONG = (
    "Turned on Alexandria. Here is a short story from Greek mythology. Daedalus was a brilliant "
    "inventor who built the labyrinth on the island of Crete. When the king refused to let him "
    "leave, he made wings of feathers and wax for himself and his son. Don't fly too close to the "
    "sun, he warned. But Icarus was young, and the sky was wide. Would you like to hear how it ends?"
)


def log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def piper(voice: str, text: str) -> tuple[bytes, int]:
    """One sentence over the Wyoming protocol: a JSON line, then optional data and audio."""
    with socket.create_connection(PIPER, timeout=60) as s, s.makefile("rb") as f:
        request = {"type": "synthesize", "data": {"text": text, "voice": {"name": voice}}}
        s.sendall(json.dumps(request).encode() + b"\n")
        pcm, rate = b"", 22050
        while line := f.readline():
            head = json.loads(line)
            data = head.get("data") or {}
            if head.get("data_length"):
                data |= json.loads(f.read(head["data_length"]))
            payload = f.read(head["payload_length"]) if head.get("payload_length") else b""
            if head["type"] == "audio-start":
                rate = data["rate"]
            elif head["type"] == "audio-chunk":
                pcm += payload
            elif head["type"] == "audio-stop":
                break
            elif head["type"] == "error":
                raise OSError(data.get("text", "Piper reported an error"))
    return pcm, rate


def kokoro(voice: str, text: str) -> tuple[bytes, int]:
    body = {"model": "kokoro", "voice": voice, "input": text, "response_format": "pcm", "stream": False}
    request = urllib.request.Request(f"{KOKORO}/v1/audio/speech", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as r:
        return r.read(), 24000


def start() -> None:
    log("Starting Kokoro on Thoth, the first time this downloads the image ...")
    subprocess.run(["docker", "run", "-d", "--rm", "--name", NAME, "--security-opt", "no-new-privileges",
                    "-p", f"127.0.0.1:{PORT}:8880", IMAGE], check=True, stdout=sys.stderr)
    for _ in range(90):
        try:
            with urllib.request.urlopen(f"{KOKORO}/health", timeout=3):
                return
        except OSError:
            time.sleep(2)
    raise OSError("Kokoro did not start within three minutes")


def compare(archive: tarfile.TarFile, number: int, label: str, speak) -> None:
    try:
        speak(SHORT)  # warm up, not counted
        t0 = time.monotonic()
        speak(SHORT)
        t1 = time.monotonic()
        pcm, rate = speak(LONG)
        t2 = time.monotonic()
    except OSError as err:  # includes HTTP errors
        log(f"  {label:16} failed: {err}")
        return
    if not pcm:
        log(f"  {label:16} gave no sound")
        return
    sound = io.BytesIO()
    with wave.open(sound, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    info = tarfile.TarInfo(f"{number}-{label}.wav")
    info.size, info.mtime = len(sound.getvalue()), int(time.time())
    archive.addfile(info, io.BytesIO(sound.getvalue()))
    log(f"  {label:16} command {t1 - t0:5.2f} s, story {t2 - t1:5.2f} s for {len(pcm) / 2 / rate:4.1f} s of speech")


def main() -> None:
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as archive:
        log("Time until the sound is ready:")
        for number, (label, voice) in enumerate(PIPER_VOICES.items(), 1):
            compare(archive, number, label, lambda text, v=voice: piper(v, text))
        try:
            start()
            for number, voice in enumerate(KOKORO_VOICES, len(PIPER_VOICES) + 1):
                compare(archive, number, "kokoro-" + voice, lambda text, v=voice: kokoro(v, text))
        except (OSError, subprocess.CalledProcessError) as err:
            log(f"Kokoro is not available: {err}")
        finally:
            subprocess.run(["docker", "stop", NAME], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("Done. Kokoro is stopped again.")


main()
