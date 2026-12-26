"""Exact transcripts on Talos: fetch from Daedalus, transcribe on Thoth, send back."""
import io
import json
import socket
import sys
import threading
import wave
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "system"))
import exact  # noqa: E402


def _wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\1\0" * 40000)
    return buf.getvalue()


def _whisper(monkeypatch, answer=None):
    """Tiny Wyoming server; answer None = closes the connection like a crash."""
    server = socket.create_server(("127.0.0.1", 0))
    got = []

    def serve():
        conn, _ = server.accept()
        with conn, conn.makefile("rb") as r:
            while True:
                head = json.loads(r.readline())
                r.read(head.get("payload_length", 0))
                got.append(head["type"])
                if head["type"] == "audio-stop":
                    break
            if answer is not None:
                data = json.dumps({"text": answer}).encode()
                head = json.dumps({"type": "transcript", "data_length": len(data)}).encode()
                conn.sendall(head + b"\n" + data)

    threading.Thread(target=serve, daemon=True).start()
    monkeypatch.setattr(exact, "HQ_STT", f"127.0.0.1:{server.getsockname()[1]}")
    return got


def _daedalus(monkeypatch, queue):
    calls = []

    def post(url, token, path, body):
        calls.append((path, body))
        if path == "next":
            return (200, *queue.pop(0)) if queue else (204, None, b"")
        return 200, None, b""

    monkeypatch.setattr(exact, "_post", post)
    monkeypatch.setattr(exact, "journal_target", lambda: ("https://x", "t"))
    monkeypatch.setattr(sys, "argv", ["exact.py", "--night"])
    return calls


def test_transcript_is_sent_back(monkeypatch):
    got = _whisper(monkeypatch, " Turn on the kitchen. ")
    calls = _daedalus(monkeypatch, [("7", _wav())])
    assert exact.main() == 0
    assert got[:2] == ["transcribe", "audio-start"] and got[-1] == "audio-stop"
    assert calls[0] == ("next", {"all": True})
    assert calls[1] == ("result", {"turn": 7, "text": "Turn on the kitchen."})


def test_whisper_failure_keeps_the_entry_open(monkeypatch):
    _whisper(monkeypatch)
    calls = _daedalus(monkeypatch, [("7", _wav())])
    assert exact.main() == 1
    assert [c[0] for c in calls] == ["next"]


@pytest.mark.parametrize("broken", [b"", b"nope", _wav()[:20]])
def test_broken_recording_is_not_tried_again(monkeypatch, broken):
    monkeypatch.setattr(exact, "HQ_STT", "127.0.0.1:1")
    assert exact.transcribe(broken) == ""
