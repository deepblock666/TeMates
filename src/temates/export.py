"""纪要导出：Markdown / Word(.docx) / TXT / JSON / SRT 字幕。"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from .models import Minutes, fmt_ts


def _bullets(items: list[str]) -> list[str]:
    return [f"- {x}" for x in items] or ["- （无）"]


def to_markdown(minutes: Minutes, include_transcript: bool = True) -> str:
    m = minutes
    lines = [
        f"# {m.title} · 会议纪要",
        "",
        f"- 日期：{m.date}",
        f"- 时长：{fmt_ts(m.duration)}",
        f"- 参会人：{'、'.join(m.speakers) or '（未识别）'}",
        f"- 生成方式：{m.engine}",
        "",
        "## 智能摘要",
        *_bullets(m.summary),
        "",
        "## 议题与要点",
        *_bullets(m.topics),
        "",
        "## 会议决议",
        *_bullets(m.decisions),
        "",
        "## 待办事项",
    ]
    if m.actions:
        lines += ["| 事项 | 负责人 | 截止时间 |", "| --- | --- | --- |"]
        lines += [
            f"| {a.task.replace('|', '｜')} | {a.owner or '待定'} | {a.due or '待定'} |"
            for a in m.actions
        ]
    else:
        lines.append("- （无）")
    lines += ["", "## 风险与阻塞", *_bullets(m.risks)]
    lines += ["", "## 待确认问题", *_bullets(m.questions)]
    if m.keywords:
        lines += ["", "## 关键词", "、".join(m.keywords)]
    if include_transcript and m.segments:
        lines += ["", "## 逐字稿", ""]
        lines += [f"**[{fmt_ts(s.start)}] {s.speaker}**：{s.text}" for s in m.segments]
    lines += ["", "---", "由 TeMates 生成"]
    return "\n".join(lines) + "\n"


def to_text(minutes: Minutes) -> str:
    md = to_markdown(minutes)
    return md.replace("**", "").replace("| --- | --- | --- |", "")


def to_srt(minutes: Minutes) -> str:
    def ts(sec: float) -> str:
        ms = int(sec * 1000)
        h, ms = divmod(ms, 3600000)
        mi, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{mi:02d}:{s:02d},{ms:03d}"

    blocks = [
        f"{i}\n{ts(s.start)} --> {ts(max(s.end, s.start + 0.5))}\n{s.speaker}: {s.text}"
        for i, s in enumerate(minutes.segments, 1)
    ]
    return "\n\n".join(blocks) + "\n"


def write_docx(minutes: Minutes, path: Path) -> None:
    """零依赖写 .docx（Office Open XML）。"""
    paragraphs: list[tuple[str, str]] = [(minutes.title + " · 会议纪要", "Title")]
    for line in to_markdown(minutes).split("\n")[1:]:
        if line.startswith("## "):
            paragraphs.append((line[3:], "Heading1"))
        elif line.startswith("# "):
            paragraphs.append((line[2:], "Heading1"))
        elif line.strip() and not line.startswith("| ---"):
            paragraphs.append((line.replace("**", ""), "Normal"))

    def para(text: str, style: str) -> str:
        return (
            f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
            f'<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
        )

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>" + "".join(para(t, s) for t, s in paragraphs) + "</w:body></w:document>"
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/>'
        '<w:rPr><w:b/><w:sz w:val="40"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>'
        '<w:rPr><w:b/><w:sz w:val="28"/></w:rPr></w:style></w:styles>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/></Relationships>'
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/></Relationships>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document)
        zf.writestr("word/styles.xml", styles)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)


def export_all(minutes: Minutes, out_dir: str | Path, formats: list[str]) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = "".join(c if c not in '\\/:*?"<>|' else "_" for c in minutes.title).strip() or "meeting"
    written: list[Path] = []
    for fmt in formats:
        fmt = fmt.strip().lower()
        path = out / f"{stem}-纪要.{fmt}"
        if fmt == "md":
            path.write_text(to_markdown(minutes), encoding="utf-8")
        elif fmt == "txt":
            path.write_text(to_text(minutes), encoding="utf-8")
        elif fmt == "json":
            path.write_text(json.dumps(minutes.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        elif fmt == "srt":
            path = out / f"{stem}-逐字稿.srt"
            path.write_text(to_srt(minutes), encoding="utf-8")
        elif fmt == "docx":
            write_docx(minutes, path)
        else:
            continue
        written.append(path)
    return written
