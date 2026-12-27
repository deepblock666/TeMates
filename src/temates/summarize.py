"""纪要生成：大模型（OpenAI 兼容 / Ollama）优先，无 Key 时本地抽取式兜底。"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from collections import Counter

from .models import ActionItem, Minutes, Segment, fmt_ts

_STOP = set(
    "的了是在我有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定行学法所民得经十三之进着等部度家电力里如水化高自二理起小物现实加量都两体制机当使点从业本去把性好应开它合还因由其些然前外天政四日那社义事平形相全表间样与关各重新线内数正心反你明看原又么利比或但质气第向道命此变条只没结解问意建月公无系军很情者最立代想已通并提直题党程展五果料象员革位入常文总次品式活设及管特件长求老头基资边流路级少图山统接知较将组见计别她手角期根论运农指几九区强放决西被干做必战先回则任取据处队南给色光门即保治北造百规热领七海口东导器压志世金增争济阶油思术极交受联什认六共权收证改清己美再采转更单风切打白教速花带安场身车例真务具万每目至达走积示议声报斗完类八离华名确才科张信马节话米整空元况今集温传土许步群广石记需段研界拉林律叫且究观越织装影算低持音众书布复容儿须际商非验连断深难近矿千周委素技备半办青省列习响约支般史感劳便团往酸历市克何除消构府称太准精值号率族维划选标写存候毛亲快效斯院查江型眼王按格养易置派层片始却专状育厂京识适属圆包火住调满县局照参红细引听该铁价严龙飞".split()
)
_DECISION = re.compile(r"(决定|决议|同意|通过|确定|拍板|就这么定|agreed|decided|approved|we will go with)", re.I)
_ACTION = re.compile(
    r"(负责|跟进|待办|行动项|截止|deadline|todo|action item|please|需要.{0,12}(完成|提交|提供|确认|整理|发送)|"
    r"(完成|提交|提供|整理|发送|确认).{0,20}(之前|以前|前$)|by (monday|tuesday|wednesday|thursday|friday|tomorrow|next))",
    re.I,
)
_RISK = re.compile(r"(风险|问题|困难|阻塞|延期|担心|隐患|risk|issue|blocker|delay|concern)", re.I)
_DUE = re.compile(
    r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}月\d{1,2}日|本周[一二三四五六日天]|下周[一二三四五六日天]?|"
    r"明天|后天|月底|周[一二三四五六日天]前|by [A-Za-z]+ \d{1,2})"
)
_OWNER = re.compile(
    r"@([\w\u4e00-\u9fff]{1,12})"
    r"|(?:请|由)([\u4e00-\u9fff]{2,4})(?:负责|跟进|牵头)"
    r"|(?:^|[，。；、\s])([\u4e00-\u9fff]{2,3})负责"
)


def _sentences(segments: list[Segment]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for seg in segments:
        for piece in re.split(r"(?<=[。！？!?；;])\s*", seg.text):
            piece = piece.strip()
            if len(piece) >= 6:
                out.append((seg.speaker, piece))
    return out


def _keywords(text: str, top: int = 10) -> list[str]:
    counter: Counter[str] = Counter()
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", text):
        counter[word] += 1
    han = re.findall(r"[\u4e00-\u9fff]+", text)
    for run in han:
        for i in range(len(run) - 1):
            gram = run[i : i + 2]
            if gram[0] not in _STOP and gram[1] not in _STOP:
                counter[gram] += 1
    return [w for w, c in counter.most_common(top * 2) if c >= 2][:top]


def extractive_minutes(segments: list[Segment], title: str) -> Minutes:
    """无大模型时的本地纪要：按词频给句子打分，规则抽取决议/待办/风险。"""
    sents = _sentences(segments)
    full = " ".join(s.text for s in segments)
    keywords = _keywords(full)
    kw_set = set(keywords)

    def score(text: str) -> float:
        hits = sum(1 for k in kw_set if k in text)
        bonus = 2.0 if _DECISION.search(text) else 0.0
        return hits + bonus - max(0, len(text) - 90) / 60.0

    ranked = sorted(sents, key=lambda x: score(x[1]), reverse=True)
    summary, seen = [], set()
    for _, text in ranked:
        key = text[:24]
        if key in seen:
            continue
        seen.add(key)
        summary.append(text)
        if len(summary) >= 6:
            break

    def pick(pattern: re.Pattern, limit: int = 10) -> list[str]:
        out: list[str] = []
        for speaker, text in sents:
            if pattern.search(text) and text not in out:
                out.append(f"{text}（{speaker}）" if speaker != "发言人" else text)
            if len(out) >= limit:
                break
        return out

    actions: list[ActionItem] = []
    for speaker, text in sents:
        if not _ACTION.search(text):
            continue
        owner_m = _OWNER.search(text)
        owner = next((g for g in owner_m.groups() if g), "") if owner_m else ""
        if not owner and speaker not in ("发言人", "我"):
            owner = speaker
        due_m = _DUE.search(text)
        actions.append(ActionItem(task=text, owner=owner, due=due_m.group(1) if due_m else ""))
        if len(actions) >= 15:
            break

    questions = [t for _, t in sents if t.endswith(("？", "?"))][:8]
    return Minutes(
        title=title,
        summary=summary or ["（逐字稿过短，未能生成摘要）"],
        topics=keywords[:6],
        decisions=pick(_DECISION),
        actions=actions,
        risks=pick(_RISK),
        questions=questions,
        keywords=keywords,
        segments=segments,
        engine="extractive（本地抽取）",
    )


# ---------------------------------------------------------------- 大模型纪要
_PROMPT = """你是专业会议秘书。根据下面的会议逐字稿生成结构化纪要，只输出 JSON，不要解释。
JSON 字段：
{"summary": ["3-6条核心摘要"], "topics": ["议题"], "decisions": ["已达成的决议"],
 "actions": [{"task": "待办事项", "owner": "负责人，没有则空", "due": "截止时间，没有则空"}],
 "risks": ["风险与阻塞"], "questions": ["待确认问题"], "keywords": ["关键词"]}
要求：忠实原文，不编造人名、数字与日期；待办尽量写清负责人和截止时间；中文输出。"""


def _chat(messages: list[dict]) -> str:
    """OpenAI 兼容接口或本地 Ollama，返回助手文本。"""
    api_key = os.getenv("TEMATES_LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    ollama_model = os.getenv("TEMATES_OLLAMA_MODEL")
    if api_key:
        base = os.getenv("TEMATES_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = os.getenv("TEMATES_LLM_MODEL", "gpt-4o-mini")
        url, headers = f"{base}/chat/completions", {"Authorization": f"Bearer {api_key}"}
        payload = {"model": model, "messages": messages, "temperature": 0.2}
    elif ollama_model:
        host = os.getenv("TEMATES_OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        url, headers = f"{host}/api/chat", {}
        payload = {"model": ollama_model, "messages": messages, "stream": False}
    else:
        raise RuntimeError("未配置大模型")
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.loads(resp.read().decode())
    if "choices" in data:
        return data["choices"][0]["message"]["content"]
    return data["message"]["content"]


def _transcript_text(segments: list[Segment]) -> str:
    return "\n".join(f"[{fmt_ts(s.start)}] {s.speaker}: {s.text}" for s in segments)


def llm_minutes(segments: list[Segment], title: str) -> Minutes:
    text = _transcript_text(segments)
    # 长会议先分段压缩，再汇总，避免超出上下文
    if len(text) > 24000:
        chunks = [text[i : i + 12000] for i in range(0, len(text), 12000)]
        notes = []
        for idx, chunk in enumerate(chunks, 1):
            notes.append(
                _chat(
                    [
                        {"role": "system", "content": "把这段会议逐字稿压缩成要点笔记，保留决议、待办（负责人/截止）、风险与关键数字。"},
                        {"role": "user", "content": f"第{idx}段：\n{chunk}"},
                    ]
                )
            )
        text = "\n\n".join(notes)
    raw = _chat(
        [
            {"role": "system", "content": _PROMPT},
            {"role": "user", "content": f"会议标题：{title}\n\n逐字稿：\n{text}"},
        ]
    )
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise RuntimeError("大模型未返回 JSON")
    data = json.loads(m.group(0))
    actions = [
        ActionItem(str(a.get("task", "")), str(a.get("owner", "")), str(a.get("due", "")))
        for a in data.get("actions", [])
        if isinstance(a, dict) and a.get("task")
    ]
    def str_list(key: str) -> list[str]:
        return [str(x) for x in data.get(key, []) if str(x).strip()]

    return Minutes(
        title=title,
        summary=str_list("summary"),
        topics=str_list("topics"),
        decisions=str_list("decisions"),
        actions=actions,
        risks=str_list("risks"),
        questions=str_list("questions"),
        keywords=str_list("keywords"),
        segments=segments,
        engine="llm",
    )


def make_minutes(segments: list[Segment], title: str, use_llm: bool = True) -> Minutes:
    if use_llm and (os.getenv("TEMATES_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("TEMATES_OLLAMA_MODEL")):
        try:
            return llm_minutes(segments, title)
        except Exception as exc:  # 大模型失败不丢纪要，降级本地抽取
            print(f"[TeMates] 大模型纪要失败（{exc}），改用本地抽取式摘要。", file=sys.stderr)
    return extractive_minutes(segments, title)
