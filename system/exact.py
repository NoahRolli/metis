#!/usr/bin/env python3
"""Exact transcripts: the large Whisper on Thoth reads journal recordings once more.

Thoth gets loud and warm, so this does not run after every sentence:
  exact.py          every minute: only entries requested with the button in the journal
  exact.py --night  03:00: every entry that has no exact transcript yet

The recordings live on Daedalus, which cannot reach Thoth itself. This script on Talos
fetches one, has it transcribed and sends the text back. Nothing is written to disk.
URL and token come from the Metis integration options, like in audio_push.py.
"""

import io
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.request
import wave

from audio_push import journal_target

HQ_STT = os.environ.get("HQ_STT", "")  # "host:port" of the large Whisper (Wyoming), empty = off
HQ_TIMEOUT = 180  # seconds: large-v3 runs on Thoth's CPU
MAX_PER_RUN = 1000  # safety net, a run normally ends when nothing is left


def _event(sock, kind, data=None, payload=b""):
    head = {"type": kind, "data": data or {}}
    if payload:
        head["payload_length"] = len(payload)
    sock.sendall(json.dumps(head).encode() + b"\n" + payload)


def transcribe(wav: bytes) -> str:
    """Wyoming protocol: transcribe, audio-start, chunks, audio-stop -> transcript.

    Unusable recording: "" (never tried again). Thoth not reachable: OSError.
    """
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            fmt = {"rate": w.getframerate(), "width": w.getsampwidth(), "channels": w.getnchannels()}
            pcm = w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        return ""
    host, port = HQ_STT.rsplit(":", 1)
    with socket.create_connection((host, int(port)), timeout=10) as sock:
        sock.settimeout(HQ_TIMEOUT)
        _event(sock, "transcribe", {"language": "en"})
        _event(sock, "audio-start", fmt)
        for i in range(0, len(pcm), 32000):
            _event(sock, "audio-chunk", fmt, pcm[i:i + 32000])
        _event(sock, "audio-stop")
        reader = sock.makefile("rb")
        while True:
            line = reader.readline()
            if not line:
                raise ConnectionError("Whisper closed the connection")
            head = json.loads(line)
            data = head.get("data") or {}
            if head.get("data_length"):
                data.update(json.loads(reader.read(head["data_length"])))
            if head.get("payload_length"):
                reader.read(head["payload_length"])
            if head.get("type") == "transcript":
                return (data.get("text") or "").strip()[:1000]


def _post(url, token, path, body):
    req = urllib.request.Request(
        f"{url}/api/metis/exact/{path}", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15, context=ssl.create_default_context()) as r:
        return r.status, r.headers.get("X-Turn-Id"), r.read()


def main() -> int:
    night = "--night" in sys.argv[1:]
    url, token = journal_target()
    if not (url and token and HQ_STT):
        return 0
    done = 0
    try:
        while done < MAX_PER_RUN:
            status, turn, wav = _post(url, token, "next", {"all": night})
            if status != 200 or not turn:
                break
            text = transcribe(wav)
            try:
                _post(url, token, "result", {"turn": int(turn), "text": text})
            except urllib.error.HTTPError as err:
                if err.code != 404:  # 404: deleted in the meantime, go on
                    raise
            done += 1
    except (OSError, ValueError) as err:  # Thoth or Olymp not reachable: next run tries again
        print(f"Stopped after {done}: {type(err).__name__}: {err}", file=sys.stderr)
        return 1
    if done:
        print(f"{done} exact transcripts")  # the number only, never the text
    return 0


if __name__ == "__main__":
    sys.exit(main())
