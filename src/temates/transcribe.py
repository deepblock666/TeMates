"""语音转写：本地 faster-whisper（离线）或 OpenAI 兼容转写接口。"""
from __future__ import annotations

import json
import os
import struct
import tempfile
import urllib.request
import uuid
import wave
from pathlib import Path

from .models import Segment


def _local_transcribe(path: Path, model: str, language: str | None, speaker: str) -> list[Segment]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "未安装本地转写引擎，请执行：pip install 'temates[asr]'"
            "（或改用 --engine openai 并设置 OPENAI_API_KEY）"
        ) from exc
    whisper = WhisperModel(model, device="auto", compute_type="auto")
    segments, _info = whisper.transcribe(
        str(path), language=language, vad_filter=True, beam_size=5
    )
    return [
        Segment(float(s.start), float(s.end), speaker, s.text.strip())
        for s in segments
        if s.text.strip()
    ]


def _openai_transcribe(path: Path, model: str, language: str | None, speaker: str) -> list[Segment]:
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("TEMATES_LLM_API_KEY")
    if not api_key:
        raise RuntimeError("云端转写需要 OPENAI_API_KEY")
    base = os.getenv("TEMATES_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    boundary = uuid.uuid4().hex
    fields = {"model": model or "whisper-1", "response_format": "verbose_json"}
    if language:
        fields["language"] = language
    body = b""
    for name, value in fields.items():
        body += (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n"
        ).encode()
    body += (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
        f"filename=\"{path.name}\"\r\nContent-Type: application/octet-stream\r\n\r\n"
    ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"{base}/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(req, timeout=1800) as resp:
        data = json.loads(resp.read().decode())
    rows = data.get("segments") or [{"start": 0, "end": 0, "text": data.get("text", "")}]
    return [
        Segment(float(r.get("start", 0)), float(r.get("end", 0)), speaker, str(r.get("text", "")).strip())
        for r in rows
        if str(r.get("text", "")).strip()
    ]


def _split_stereo(path: Path) -> tuple[Path, Path] | None:
    """双声道录音拆成左右单声道：左=我的麦克风，右=会议系统声音。"""
    try:
        with wave.open(str(path), "rb") as wf:
            if wf.getnchannels() != 2 or wf.getsampwidth() != 2:
                return None
            frames, rate = wf.readframes(wf.getnframes()), wf.getframerate()
    except (wave.Error, EOFError):
        return None
    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    paths: list[Path] = []
    for channel in (0, 1):
        mono = struct.pack(f"<{len(samples) // 2}h", *samples[channel::2])
        tmp = Path(tempfile.mkstemp(suffix=f"-ch{channel}.wav")[1])
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(mono)
        paths.append(tmp)
    return paths[0], paths[1]


def transcribe_audio(
    path: str | Path,
    engine: str = "local",
    model: str = "small",
    language: str | None = "zh",
    split_channels: bool = False,
) -> list[Segment]:
    p = Path(path)
    run = _openai_transcribe if engine == "openai" else _local_transcribe
    use_model = model if engine == "local" else ("" if model == "small" else model)
    if split_channels:
        pair = _split_stereo(p)
        if pair:
            left, right = pair
            try:
                mine = run(left, use_model, language, "我")
                others = run(right, use_model, language, "会议对方")
            finally:
                left.unlink(missing_ok=True)
                right.unlink(missing_ok=True)
            return sorted(mine + others, key=lambda s: s.start)
    return run(p, use_model, language, "发言人")
