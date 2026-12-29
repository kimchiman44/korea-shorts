"""Standalone regression tests for the six Codex tools. No API keys or network."""
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / ".agents" / "skills"


def tool(path):
    spec = importlib.util.spec_from_file_location(path.split("/")[-1], ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hook = tool("yt-script/hookscore.py")
title = tool("yt-package/title.py")
swipe = tool("yt-viral/swipe.py")
retention = tool("yt-retention/retention.py")
deadair = tool("yt-edit/deadair.py")
chapters = tool("yt-chapters/chapters.py")


class KoreanTools(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def cli(self, module, *args):
        cmd = [sys.executable, "-IB", module.__file__, *args, "--json"]
        data = subprocess.check_output(cmd, cwd=self.root, text=True, timeout=10)
        return json.loads(data)

    def test_hook_panel_and_all_rules(self):
        self.assertEqual(len({row["id"] for row in hook.FORMULAS}), 21)
        for formula in hook.FORMULAS:
            for pattern in formula["match"]:
                re.compile(pattern)
        good = "군번은 하나인데 군번줄은 왜 두 장이었을까요？"
        parts, score, formula, _ = hook.score(good)
        self.assertEqual(len(parts), 5)
        self.assertTrue(all(0 < v <= 100 for v in parts.values()))
        self.assertEqual(score, round(0.6*sum(parts.values())/5 + 0.4*min(parts.values())))
        self.assertGreater(score, hook.score("오늘은 정말 놀라운 대박 영상입니다.")[1])
        self.assertEqual(formula, "The Question")
        self.assertEqual(hook.score("...")[1], 0)
        self.assertEqual(self.cli(hook, "--hook", good)[0]["verdict"], score)
        self.assertEqual(hook.score("Why do your videos stop at 30 seconds?")[2], "The Question")

    def test_title_pairing_with_particles(self):
        t = "한글에서 받침을 다 빼면 몇 글자가 남을까요?"
        repeated = self.cli(title, "--title", t, "--thumb", "한글 받침")[0]
        self.assertIn("duplicate", dict(repeated["issues"]))
        self.assertGreater(title.check(t, ["강 간", "감"])["score"], repeated["score"])
        self.assertIn("thumb-length", dict(title.check(t, "강 간 감 가")["issues"]))
        self.assertIn("mobile", dict(title.check("한글" * 22)["issues"]))
        self.assertIn("vague", dict(title.check("충격적인 비밀")["issues"]))
        self.assertEqual(title.check(" ")["score"], 0)

    def test_outliers_use_own_channel_and_unrounded_median(self):
        rows = [dict(channel=ch, title=f"{ch} 실험 {n}", views=views)
                for ch, values in [("A", [1, 4, 5, 18]), ("B", [500, 600, 700, 800]), ("C", [90, 110])]
                for n, views in enumerate(values)]
        rows.extend([rows[0], dict(channel="A", title="bad", views="NaN")])
        summary = swipe.analyze(rows, minimum=2)
        self.assertEqual(summary["skipped_rows"], {"duplicate": 1, "invalid": 1})
        self.assertEqual(summary["skipped_thin_channels"], [("C", 2)])
        self.assertEqual([(r["channel"], r["median"], r["multiple"]) for r in summary["outliers"]],
                         [("A", 4.5, 4.0)])
        rows = [dict(title=f"{i}개를 빼면?", viewCount=count) for i, count in enumerate([0, 0, 0, 90])]
        path = self.root / "sample.json"
        path.write_text(json.dumps(dict(channelId="D", videos=rows)), encoding="utf-8")
        self.assertEqual(self.cli(swipe, path, "--min", "2")["skipped_zero_median"], ["D"])

    def test_curve_units_replays_and_speech(self):
        # YouTube Analytics rows have two ratios, neither column is percent.
        points = [(i/100, 1.4 if i <= 5 else 1.05) for i in range(1, 101)]
        cues = [(1.2, 2.1, "군번줄 두 장")]
        result = retention.analyze(points, 36, axis="ratio", unit="ratio", cues=cues)
        self.assertAlmostEqual(result["start"], 140)
        self.assertEqual(result["hook_leak"], 35)
        self.assertEqual(result["opening"], 3)
        self.assertEqual(result["cliffs"][0]["at_seconds"], 1.8)
        self.assertEqual(result["said"]["1.8"], cues[0][2])
        for axis, scale in [("percent", 100), ("seconds", 36)]:
            rows = [(scale*x, 100*y) for x, y in points]
            self.assertEqual(retention.analyze(rows, 36, axis=axis, cues=cues), result)

    def test_short_second_axis_and_long_window(self):
        rows = [(i, 100 - int(i >= 8)*30) for i in range(36)]
        self.assertEqual(retention.analyze(rows)["hook_leak"], 0)
        self.assertEqual(retention.analyze(rows, 90)["hook_leak"], 30)
        self.assertEqual(retention.analyze(rows, opening=10)["hook_leak"], 30)
        unknown = retention.analyze(rows, axis="percent")
        self.assertIsNone(unknown["cliffs"][0]["at_seconds"])
        self.assertFalse(unknown["said"])
        self.assertEqual(unknown["position_unit"], "percent")

    def test_malformed_curve_does_not_fabricate_metrics(self):
        rows = [(i, 100) for i in range(10)]
        for bad in [rows[:3], rows[::-1], rows + [(9, 60)], rows + [(10, None)],
                    rows + [(10, float("nan"))], rows + [(float("inf"), 0)]]:
            with self.assertRaises(ValueError):
                retention.analyze(bad, 30)
        path = self.root / "curve.csv"
        for header in ["elapsedVideoTimeRatio,views", "시간,유지율", "초,조회수"]:
            path.write_text(header + "\n0,100\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                retention.load_csv(path)

    def test_csv_and_srt_cliff(self):
        path = self.root / "curve.csv"
        path.write_text("elapsedVideoTimeRatio,audienceWatchRatio\n" +
                        "".join(f"{i/100},{1 if i <= 5 else .6}\n" for i in range(1, 101)),
                        encoding="utf-8-sig")
        cues = self.root / "match.srt"
        cues.write_text("1\n00:00:01,100 --> 00:00:02,500\n받침 개수\n", encoding="utf-8")
        result = self.cli(retention, path, "--duration", "36", "--transcript", cues)
        self.assertEqual(result["said"], {"1.8": "받침 개수"})
        self.assertEqual(result["hook_leak"], 40)
        with self.assertRaises(ValueError):
            retention.load_csv(path, "percent", "ratio")

    def test_whisper_json_and_edit_decisions(self):
        path = self.root / "cut.json"
        rows = [dict(start=i, end=i+.8, text=t)
                for i, t in enumerate(["다 같이 세어 볼까요?", "음...", "다 같이 세어 볼까요?", "399"])]
        for data in [rows, dict(segments=rows)]:
            path.write_text(json.dumps(data), encoding="utf-8")
            cuts = self.cli(deadair, path)["cuts"]
            self.assertEqual([c["kind"] for c in cuts], ["REPEAT", "FILLER"])
        rows[2]["start"] = rows[1]["start"]
        path.write_text(json.dumps(rows), encoding="utf-8")
        with self.assertRaises(ValueError):
            deadair.load(path)

    def test_vtt_number_preservation_and_chapter_minimum(self):
        path = self.root / "v.vtt"
        data = ["WEBVTT"] + [f"{i}\n00:{i:02d}.000 --> 00:{i+5:02d}.000\n{t}"
                             for i, t in zip(range(0, 30, 5), ["399", "받침", "모음", "자음", "유니코드", "태극기"])]
        path.write_text("\n\n".join(data), encoding="utf-8")
        cues = deadair.load(path)
        self.assertEqual(cues[0][2], "399")
        report = self.cli(chapters, path, "--target", "7")
        self.assertTrue(report["valid"])
        self.assertEqual([c["label"] for c in report["chapters"]], ["00:00", "00:10", "00:20"])
        self.assertIn("받침", report["chapters"][0]["draft_title"])
        self.assertFalse(chapters.analyze(cues[:-1])["valid"])
        self.assertFalse(deadair.analyze(cues)["cuts"])
        gap = deadair.analyze(cues[:1] + cues[2:])["cuts"][0]
        self.assertEqual((gap["kind"], gap["start"], gap["end"]), ("DEAD", 5.225, 9.775))


if __name__ == "__main__":
    unittest.main()
