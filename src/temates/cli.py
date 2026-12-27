"""TeMates 命令行：录音 / 转写 / 生成纪要 / Web 界面。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .export import export_all, to_srt
from .models import Minutes
from .parsers import parse_transcript_file
from .summarize import make_minutes
from .transcribe import transcribe_audio

_AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".mp4", ".flac", ".ogg", ".webm", ".aac"}


def _add_asr_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--engine", choices=["local", "openai"], default="local",
                        help="转写引擎：local=faster-whisper 离线，openai=云端接口")
    parser.add_argument("--model", default="small",
                        help="本地模型 tiny/base/small/medium/large-v3，或云端模型名")
    parser.add_argument("--language", default="zh", help="语言代码，自动识别传 auto")
    parser.add_argument("--split-channels", action="store_true",
                        help="双声道录音分开转写：左声道=我，右声道=会议对方")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="temates", description="TeMates · Teams 会议记录与智能纪要")
    parser.add_argument("--version", action="version", version=f"TeMates {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("devices", help="列出录音设备（找麦克风与虚拟声卡编号）")

    rec = sub.add_parser("record", help="录制 Teams 会议（麦克风 + 系统声音）")
    rec.add_argument("-o", "--output", default=None, help="输出 WAV 路径")
    rec.add_argument("--mic", default=None, help="麦克风设备编号或名称")
    rec.add_argument("--system", default=None, help="系统声音设备编号或名称（虚拟声卡）")
    rec.add_argument("--duration", type=float, default=None, help="录制秒数，不填则 Ctrl+C 停止")
    rec.add_argument("--then-minutes", action="store_true", help="录完直接转写并生成纪要")
    rec.add_argument("--title", default="Teams 会议")
    _add_asr_args(rec)

    tr = sub.add_parser("transcribe", help="音频转逐字稿（SRT/TXT/JSON）")
    tr.add_argument("input")
    tr.add_argument("-o", "--output", default=None)
    _add_asr_args(tr)

    mi = sub.add_parser("minutes", help="由录音或 Teams 逐字稿生成会议纪要")
    mi.add_argument("input", help="录音文件，或 Teams 导出的 .vtt/.srt/.docx/.txt/.json")
    mi.add_argument("--title", default=None)
    mi.add_argument("--out", default="output", help="输出目录")
    mi.add_argument("--format", default="md,docx,txt,json,srt", help="导出格式，逗号分隔")
    mi.add_argument("--no-llm", action="store_true", help="不用大模型，只用本地抽取式摘要")
    _add_asr_args(mi)

    web = sub.add_parser("serve", help="启动本地 Web 界面")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8765)
    return parser


def _device(value: str | None):
    if value is None:
        return None
    return int(value) if value.isdigit() else value


def _minutes_from_input(args, path: Path, title: str) -> Minutes:
    if path.suffix.lower() in _AUDIO_SUFFIXES:
        language = None if args.language == "auto" else args.language
        segments = transcribe_audio(
            path, engine=args.engine, model=args.model,
            language=language, split_channels=args.split_channels,
        )
    else:
        segments = parse_transcript_file(path)
    if not segments:
        raise SystemExit(f"[TeMates] 没能从 {path} 读到内容，请检查文件。")
    return make_minutes(segments, title, use_llm=not getattr(args, "no_llm", False))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "devices":
            from .record import list_devices

            print(list_devices())
        elif args.command == "record":
            from .record import record

            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            output = Path(args.output or f"recordings/teams-{stamp}.wav")
            record(output, mic_device=_device(args.mic),
                   system_device=_device(args.system), duration=args.duration)
            if args.then_minutes:
                if args.system:
                    args.split_channels = True
                minutes = _minutes_from_input(args, output, args.title)
                for path in export_all(minutes, "output", ["md", "docx", "txt", "json", "srt"]):
                    print(f"[TeMates] 纪要已生成：{path}")
        elif args.command == "transcribe":
            language = None if args.language == "auto" else args.language
            segments = transcribe_audio(
                args.input, engine=args.engine, model=args.model,
                language=language, split_channels=args.split_channels,
            )
            holder = Minutes(title=Path(args.input).stem, segments=segments)
            output = Path(args.output or f"{Path(args.input).stem}.srt")
            if output.suffix == ".json":
                output.write_text(
                    json.dumps([s.to_dict() for s in segments], ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            elif output.suffix == ".txt":
                output.write_text(
                    "\n".join(f"{s.speaker}: {s.text}" for s in segments), encoding="utf-8"
                )
            else:
                output.write_text(to_srt(holder), encoding="utf-8")
            print(f"[TeMates] 逐字稿已保存：{output}（{len(segments)} 段）")
        elif args.command == "minutes":
            path = Path(args.input)
            title = args.title or path.stem
            minutes = _minutes_from_input(args, path, title)
            for out_path in export_all(minutes, args.out, args.format.split(",")):
                print(f"[TeMates] 纪要已生成：{out_path}")
        elif args.command == "serve":
            from .web import run

            run(args.host, args.port)
    except RuntimeError as exc:
        print(f"[TeMates] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
