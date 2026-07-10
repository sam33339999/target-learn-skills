import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_dash():
    spec = importlib.util.spec_from_file_location("dashboard", ROOT / "scripts" / "dashboard.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

MODEL = {
    "exam": "demo-exam", "weakness": "demo-weakness",
    "exam_meta": {"pass_line": 70, "margin": 5},
    "compensator": {"name": "翻譯", "conditions": {}},
    "layers": [
        {"id": "L1", "name": "術語層"}, {"id": "L2", "name": "句式層"},
        {"id": "L3", "name": "辨析層"}, {"id": "L4", "name": "整合層", "integration": True},
    ],
    "stats": {"min_retest_n": 40, "error_band_pp": 2.5,
              "delta_zero_pp": 2.0, "knowledge_floor_pct": 20},
}

class TestBuild(unittest.TestCase):
    def setUp(self):
        self.mod = load_dash()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        (self.ns / "model.json").write_text(json.dumps(MODEL, ensure_ascii=False),
                                            encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _jsonl(self, name, rows):
        (self.ns / name).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
            encoding="utf-8")

    def test_build_with_data(self):
        self._jsonl("tax-curve.jsonl",
                    [{"retest": "R0", "loop": 0, "raw_score": 57.5,
                      "comp_score": 75.8, "tax_pp": 18.3, "n": 40}])
        self._jsonl("loop-ledger.jsonl",
                    [{"loop": 1, "target_layer": "L2", "delta_pp": 20,
                      "pre_error_rate": 40, "post_error_rate": 20}])
        self._jsonl("closed-set.jsonl",
                    [{"id": "e1", "layer": "L2", "label": "x", "state": "已內化"}])
        code = self.mod.main(["build", "--ns", str(self.ns)])
        self.assertEqual(code, 0)
        html = (self.ns / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn("demo-exam", html)
        self.assertIn("18.3", html)
        self.assertIn("已內化", html)

    def test_build_with_empty_assets(self):
        code = self.mod.main(["build", "--ns", str(self.ns)])
        self.assertEqual(code, 0)
        html = (self.ns / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn("demo-exam", html)

if __name__ == "__main__":
    unittest.main()
