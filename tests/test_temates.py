import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from temates.export import export_all, to_markdown, to_srt
from temates.parsers import parse_plain_text, parse_transcript_file, parse_transcript_text
from temates.summarize import extractive_minutes

ROOT = Path(__file__).resolve().parents[1]


class ParserTest(unittest.TestCase):
    def test_vtt_speakers(self):
        segs = parse_transcript_file(ROOT / "examples" / "sample-transcript.vtt")
        self.assertEqual(len(segs), 5)
        self.assertEqual(segs[0].speaker, "张三")
        self.assertAlmostEqual(segs[0].start, 2.0)
        self.assertIn("支付模块", segs[0].text)

    def test_plain_text_with_timestamps(self):
        segs = parse_plain_text("[00:01:05] 李四: 本周五之前提交。\n王五: 收到。")
        self.assertEqual(segs[0].speaker, "李四")
        self.assertAlmostEqual(segs[0].start, 65.0)
        self.assertEqual(segs[1].speaker, "王五")

    def test_srt(self):
        segs = parse_transcript_text(
            "1\n00:00:01,000 --> 00:00:04,000\n张三: 开始开会。\n"
        )
        self.assertEqual(segs[0].speaker, "张三")


class MinutesTest(unittest.TestCase):
    def setUp(self):
        self.segs = parse_transcript_file(ROOT / "examples" / "sample-transcript.vtt")
        self.minutes = extractive_minutes(self.segs, "上线同步会")

    def test_decisions_actions_risks(self):
        self.assertTrue(any("下周三" in d for d in self.minutes.decisions))
        self.assertTrue(self.minutes.actions)
        self.assertTrue(any(a.due for a in self.minutes.actions))
        self.assertTrue(any("风险" in r for r in self.minutes.risks))
        self.assertTrue(any("客服话术" in q for q in self.minutes.questions))

    def test_markdown_and_srt(self):
        md = to_markdown(self.minutes)
        for heading in ("智能摘要", "会议决议", "待办事项", "逐字稿"):
            self.assertIn(heading, md)
        self.assertIn("-->", to_srt(self.minutes))

    def test_export_all(self):
        with TemporaryDirectory() as tmp:
            written = export_all(self.minutes, tmp, ["md", "docx", "txt", "json", "srt"])
            self.assertEqual(len(written), 5)
            docx = next(p for p in written if p.suffix == ".docx")
            with zipfile.ZipFile(docx) as zf:
                self.assertIn("word/document.xml", zf.namelist())


if __name__ == "__main__":
    unittest.main()
