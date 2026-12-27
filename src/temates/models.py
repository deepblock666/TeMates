from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date


def fmt_ts(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


@dataclass
class Segment:
    """一段带时间戳与说话人的逐字稿。"""

    start: float
    end: float
    speaker: str
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ActionItem:
    task: str
    owner: str = ""
    due: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Minutes:
    title: str
    summary: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    actions: list[ActionItem] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    date: str = field(default_factory=lambda: date.today().isoformat())
    engine: str = "extractive"

    @property
    def speakers(self) -> list[str]:
        seen: list[str] = []
        for seg in self.segments:
            if seg.speaker and seg.speaker not in seen:
                seen.append(seg.speaker)
        return seen

    @property
    def duration(self) -> float:
        return max((s.end for s in self.segments), default=0.0)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d
