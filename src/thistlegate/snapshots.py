"""File snapshots: numbered sentences and typed values."""
import hashlib
import re
from decimal import Decimal
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
_VALUE_RE = re.compile(r"""
    (?<![\w.])
    (?P<full>
        (?P<sign>-)?(?P<currency>[$€£])?
        (?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)
        (?:(?P<suffix>[KMB])(?![A-Za-z])|\s(?P<word>thousand|million|billion|trillion)\b)?
        (?P<pct>%)?
    )(?![\w])""", re.VERBOSE)
_SCALE = {"K": 10**3, "thousand": 10**3, "M": 10**6, "million": 10**6,
          "B": 10**9, "billion": 10**9, "trillion": 10**12}


@dataclass
class Span:
    span_id: str
    text: str
    kind: str
    start: int
    end: int
    raw: Optional[str] = None
    number: Optional[str] = None
    unit: Optional[str] = None


@dataclass
class Snapshot:
    snapshot_id: str
    path: str
    content_sha256: str
    spans: dict = field(default_factory=dict)
    full_text: str = ""


def split_into_spans(text, snapshot_id="s1"):
    spans = {}
    parts = _SENT_SPLIT.split(text.strip()) if text.strip() else []
    pos = 0
    idx = 0
    for part in parts:
        part = part.strip()
        if not part:
            continue
        idx += 1
        start = text.find(part, pos)
        if start < 0:
            start = pos
        end = start + len(part)
        sid = f"{snapshot_id}.{idx}"
        spans[sid] = Span(sid, part, "sentence", start, end)
        pos = end
    for i, m in enumerate(_VALUE_RE.finditer(text), 1):
        vid = f"{snapshot_id}.n{i}"
        unit = m.group("currency") or m.group("pct") or None
        scale = _SCALE.get(m.group("suffix") or m.group("word"), 1)
        number = Decimal((m.group("sign") or "") + m.group("num").replace(",", "")) * scale
        spans[vid] = Span(vid, m.group("full"), "value", m.start(), m.end(),
                          raw=m.group("full"), number=str(number), unit=unit)
    return spans


def make_snapshot(path, snapshot_id):
    content = Path(path).read_text(encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return Snapshot(snapshot_id, str(path), sha, split_into_spans(content, snapshot_id), content)
