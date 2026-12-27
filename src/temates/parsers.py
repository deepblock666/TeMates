"""导入 Teams 导出的逐字稿：.vtt / .srt / .docx / .txt / .json。

Teams 会议组织者可在会议结束后下载转录文件（.docx 或 .vtt），
其中已带说话人姓名，TeMates 直接在此基础上生成纪要。
"""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .models import Segment

_TS = r"(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?)"
_CUE_RE = re.compile(rf"{_TS}\s*-->\s*{_TS}")
_VOICE_RE = re.compile(r"<v\s+([^>]+)>(.*?)</v>", re.S)
_SPEAKER_RE = re.compile(r"^([^:：\n]{1,30})[:：]\s*(.+)$", re.S)
_LINE_TS_RE = re.compile(rf"^\[?{_TS}\]?\s*(.*)$")


def parse_time(value: str) -> float:
    value = value.strip().replace(",", ".")
    parts = value.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return 0.0
    total = 0.0
    for n in nums:
        total = total * 60 + n
    return total


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_cues(text: str) -> list[Segment]:
    """解析 WebVTT / SRT 字幕式逐字稿。"""
    segments: list[Segment] = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    for block in blocks:
        lines = [ln.strip() for ln in block.strip().split("\n") if ln.strip()]
        cue_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if cue_idx is None:
            continue
        m = _CUE_RE.search(lines[cue_idx])
        if not m:
            continue
        start, end = parse_time(m.group(1)), parse_time(m.group(2))
        body = " ".join(lines[cue_idx + 1 :])
        voice = _VOICE_RE.search(body)
        if voice:
            speaker, spoken = voice.group(1).strip(), _clean(voice.group(2))
        else:
            body = _clean(body)
            sm = _SPEAKER_RE.match(body)
            if sm and len(sm.group(1)) <= 20 and " " not in sm.group(1).strip()[:1]:
                speaker, spoken = sm.group(1).strip(), sm.group(2).strip()
            else:
                speaker, spoken = "发言人", body
        if spoken:
            segments.append(Segment(start, end, speaker, spoken))
    return segments


def parse_plain_text(text: str) -> list[Segment]:
    """解析纯文本逐字稿，支持 ``[00:01:23] 张三: 内容`` 或 ``张三: 内容``。"""
    segments: list[Segment] = []
    clock = 0.0
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        start = clock
        tm = _LINE_TS_RE.match(line)
        if tm and ":" in tm.group(1):
            start = parse_time(tm.group(1))
            line = tm.group(2).strip()
        sm = _SPEAKER_RE.match(line)
        if sm and len(sm.group(1)) <= 20:
            speaker, spoken = sm.group(1).strip(), sm.group(2).strip()
        else:
            speaker, spoken = "发言人", line
        if spoken:
            end = start + max(2.0, len(spoken) / 4.0)
            segments.append(Segment(start, end, speaker, spoken))
            clock = end
    return segments


def parse_docx(path: Path) -> list[Segment]:
    """解析 Teams 导出的 .docx 转录（段落形如 ``姓名 0:01:23`` + 正文）。"""
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs: list[str] = []
    for p in root.iter(f"{{{ns['w']}}}p"):
        text = "".join(t.text or "" for t in p.iter(f"{{{ns['w']}}}t")).strip()
        if text:
            paragraphs.append(text)

    segments: list[Segment] = []
    head_re = re.compile(rf"^(.+?)\s+{_TS}$")
    i = 0
    while i < len(paragraphs):
        m = head_re.match(paragraphs[i])
        if m and i + 1 < len(paragraphs):
            start = parse_time(m.group(2))
            spoken = paragraphs[i + 1]
            segments.append(
                Segment(start, start + max(2.0, len(spoken) / 4.0), m.group(1).strip(), spoken)
            )
            i += 2
        else:
            segments.extend(parse_plain_text(paragraphs[i]))
            i += 1
    # 用下一段的开始时间修正结束时间
    for cur, nxt in zip(segments, segments[1:]):
        if nxt.start > cur.start:
            cur.end = max(cur.end if cur.end < nxt.start else nxt.start, cur.start + 0.5)
    return segments


def parse_transcript_text(text: str) -> list[Segment]:
    if "-->" in text:
        segs = parse_cues(text)
        if segs:
            return segs
    return parse_plain_text(text)


def parse_transcript_file(path: str | Path) -> list[Segment]:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".docx":
        return parse_docx(p)
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    if suffix == ".json":
        data = json.loads(text)
        rows = data.get("segments", data) if isinstance(data, dict) else data
        return [
            Segment(
                float(r.get("start", 0)),
                float(r.get("end", 0)),
                str(r.get("speaker", "发言人")),
                str(r.get("text", "")).strip(),
            )
            for r in rows
            if str(r.get("text", "")).strip()
        ]
    return parse_transcript_text(text)
