"""Run with python3 -S -m unittest discover -s tests to exercise the bare sandbox path."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "huashu-art-motion/scripts"
sys.path.insert(0, str(SCRIPTS))
from analyze_input import db_gpt, pandas_module, unreadable_text
from animate_findings import project_for
from build_html import background_config, build
from openpyxl import Workbook


class OfflineWorkflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_cli(self, script, *args, success=True):
        result = subprocess.run([sys.executable, "-S", str(SCRIPTS / script), *map(str, args)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return json.loads(result.stdout) if success else result.stderr

    def test_spreadsheet_to_reviewable_animation(self):
        csv = self.root / "orders.csv"
        csv.write_text("地区;门店;毛利\nNA;0007;0\nNA;0008;20\n东区;0007;-15\n东区;0008;\n", encoding="utf-8")
        wb = Workbook()
        sheet = wb.active
        sheet.append(["季度销售说明"])
        sheet.append(["地区", "门店", "毛利"])
        sheet.append(["NA", 7, 13])
        sheet["B3"].number_format = "0000"
        wb.create_sheet("空表")
        xlsx = self.root / "示例.xlsx"
        wb.save(xlsx)
        summary = self.run_cli("analyze_input.py", csv, xlsx, "--group-by", "地区",
                               "--metric", "毛利", "--agg", "mean", "--out-dir", self.root)
        self.assertEqual(summary["status"], "partial")
        self.assertEqual(summary["engines"], ["offline-basic"])
        self.assertEqual(len(summary["errors"]), 1)
        evidence = json.loads(Path(summary["evidence"]).read_text())
        data, sheet = evidence["sources"]
        stats = data["analysis"]["stats"]
        self.assertEqual(stats["categories"]["门店"]["labels"], ["0007", "0008"])
        group = stats["requested_group"]
        self.assertEqual(group["excluded_rows"], 1)
        self.assertEqual(group["series"], [{"label":"NA", "value":10, "count":2},
                                           {"label":"东区", "value":-15, "count":1}])
        self.assertEqual(sheet["header_row"], 2)
        self.assertEqual(sheet["analysis"]["stats"]["categories"]["门店"]["labels"], ["0007"])
        plan = self.root / "plan.json"
        rendered = self.run_cli("animate_findings.py", summary["evidence"], "--max-shots", 2,
                                "--background", "blueprint", "--save-plan", plan, "--out", self.root / "first.html")
        self.assertEqual(rendered["omitted_files"], [])
        self.assertEqual([s["chart"] for s in json.loads(plan.read_text())["shots"]], ["grouped", "grouped"])
        self.run_cli("animate_findings.py", summary["evidence"], "--plan", plan, "--out", self.root / "again.html")
        self.assertEqual((self.root / "first.html").read_bytes(), (self.root / "again.html").read_bytes())

    def test_pdf_placeholders(self):
        self.assertTrue(unreadable_text("······ ······· 160·"))
        self.assertFalse(unreadable_text("目录 ··············· 160"))

    def test_small_measurements_keep_distinct_bins_and_trend(self):
        pandas = pandas_module()
        if pandas is None:
            self.skipTest("Full DB-GPT requires NumPy and pandas")
        frame = pandas.DataFrame({"日期": pandas.date_range("2026-01-01", periods=3),
                                  "浓度": [1e-12, 2e-12, 4e-12]})
        result = db_gpt(frame, "precision")
        stats = result["stats"]
        self.assertEqual(stats["time_series"]["values"], frame["浓度"].tolist())
        bins = stats["distributions"]["浓度"]["bins"]
        self.assertEqual(len(set(bins)), 10)
        self.assertTrue(all(float(low) < float(high) for low, high in (b.split("~") for b in bins)))

    def test_wrong_image_fails_before_delivery(self):
        image = self.root / "photo.jpg"
        image.write_text("this is text")
        project = {"shots":[{"spec":str(SCRIPTS.parent / "examples/quarterly-sales.json")}],
                   "background":{"type":"image","path":"photo.jpg"}}
        with self.assertRaisesRegex(ValueError, "图片内容"):
            build(project, self.root, None, None)

    def test_photo_framing_and_transition_override(self):
        bg = {"type":"image", "path":"cover.jpg", "focus":[.75,.4], "zoom":[1.12,1]}
        result = background_config(bg, self.root, lambda path: path.name, "background")
        self.assertEqual((result["asset"],result["focus"],result["zoom"]),
                         ("cover.jpg",[.75,.4],[1.12,1]))
        with self.assertRaisesRegex(ValueError, "focus"):
            background_config({**bg,"focus":[2,.4]}, self.root, lambda path: path.name, "background")
        source = {"id":"S1", "kind":"text", "location":"第 1 段", "file":"手记.txt", "text":"临街的窗亮起。"}
        shot = {"source":"S1", "quote":source["text"]}
        plan = {"style":"archive", "shots":[shot,{**shot,"style":"keynote"},{**shot,"transition":None}]}
        eras = project_for(plan, [source], self.root)["shots"]
        self.assertEqual(eras[1]["transition"]["type"], "blurPush")
        self.assertNotIn("transition", eras[2])
