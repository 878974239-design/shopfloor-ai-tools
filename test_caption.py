"""Offline regression tests for the public caption checker. Python 3.9+."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from zipfile import ZipFile

from calculate import solve

ROOT = Path(__file__).resolve().parent


def fixture(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class CaptionAuditTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture("example.json")

    def test_cli_matches_published_output(self):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "demo.py")],
            capture_output=True, check=True
        )
        self.assertEqual(json.loads(result.stdout), fixture("expected.json"))

    def test_packaged_calculator_matches_public_code(self):
        with ZipFile(ROOT / "caption-shot-audit.zip") as package:
            self.assertIsNone(package.testzip())
            for source, local in [
                ("scripts/calculate.py", "calculate.py"),
                ("templates/example.json", "example.json"),
            ]:
                self.assertEqual(
                    package.read("caption-shot-audit/" + source).decode().splitlines(),
                    (ROOT / local).read_text(encoding="utf-8").splitlines(),
                )

    def test_srt_and_caption_table_agree(self):
        self.data.pop("captions")
        self.data.update(
            srt=("1\r\n00:00:00,500 --> 00:00:02,600\r\n烤鱼\r\n\r\n"
                 "2\r\n00:00:02,400 --> 00:00:05,100\r\n甜品"),
            targets={"1": "烤鱼", "2": "甜品"},
        )
        self.assertEqual(solve(self.data), fixture("expected.json"))

    def test_touching_edges_are_safe(self):
        a, b = self.data["captions"]
        a["end"] = b["start"] = 2000
        b["end"] = self.data["duration"]
        report = solve(self.data)
        self.assertEqual(report["压字毫秒"], [])
        self.assertEqual(report["问题"], [])

    def test_narration_keeps_timing_checks(self):
        self.data["captions"][1]["target"] = None
        result = solve(self.data)
        self.assertEqual(result["未核内容序号"], ["2"])
        self.assertEqual(result["压字毫秒"], [["1", "2", 200]])
        self.assertEqual(result["问题"][1]["缺口"], [[5000, 5100, "超片尾"]])
        self.assertIsNone(result["问题"][1]["匹配率"])

    def test_unknown_shot_is_separate_from_wrong_label(self):
        self.data["shots"][0]["end"] = 1800
        first = solve(self.data)["问题"][0]
        self.assertEqual(first["缺口"], [
            [1800, 2000, "无标注"], [2000, 2600, "无对应标签"]
        ])

    def test_tags_can_span_adjacent_shots(self):
        self.data["shots"][1]["tags"].append("烤鱼")
        self.assertEqual([x["序号"] for x in solve(self.data)["问题"]], ["2"])

    def test_repeated_caption_ids_are_rejected(self):
        self.data["captions"][1]["id"] = "1"
        with self.assertRaisesRegex(ValueError, "重复代号"):
            solve(self.data)

    def test_overlapping_shot_rows_are_rejected(self):
        self.data["shots"][1]["start"] = 1999
        with self.assertRaisesRegex(ValueError, "多标签"):
            solve(self.data)

    def test_bad_json_returns_diagnostic_and_failure_code(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "calculate.py")],
            input=b'{"duration":1,"duration":2}', capture_output=True
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("JSON 键重复", json.loads(result.stdout)["待核"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
