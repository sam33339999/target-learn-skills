import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_review():
    spec = importlib.util.spec_from_file_location("review", ROOT / "scripts" / "review.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

class VerdictCase(unittest.TestCase):
    def setUp(self):
        self.mod = load_review()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        (self.ns / "model.json").write_text(json.dumps({
            "exam": "demo", "exam_meta": {"pass_line": 70, "margin": 5},
            "stats": {"min_retest_n": 40, "error_band_pp": 2.5,
                      "delta_zero_pp": 2.0, "knowledge_floor_pct": 20},
        }), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _taxes(self, rows):
        (self.ns / "tax-curve.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def _verdict(self, *extra):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.mod.main(["verdict", "--ns", str(self.ns), "--json", *extra])
        return code, (json.loads(buf.getvalue()) if code == 0 else buf.getvalue())

    def test_graduate(self):
        self._taxes([{"retest": "R2", "loop": 8, "raw_score": 78, "tax_pp": 2.0},
                     {"retest": "R3", "loop": 12, "raw_score": 80, "tax_pp": 1.5}])
        code, v = self._verdict()
        self.assertEqual(code, 0)
        self.assertEqual(v["branch"], "graduate")
        self.assertTrue(v["cond1"] and v["cond2"])

    def test_ready_cond1_only(self):
        self._taxes([{"retest": "R3", "loop": 12, "raw_score": 78, "tax_pp": 4.2}])
        code, v = self._verdict()
        self.assertEqual(v["branch"], "ready")
        self.assertIn("去考", v["recommendation"])

    def test_knowledge_shift_cond2_only(self):
        self._taxes([{"retest": "R2", "loop": 8, "raw_score": 60, "tax_pp": 1.0},
                     {"retest": "R3", "loop": 12, "raw_score": 62, "tax_pp": 0.5}])
        code, v = self._verdict()
        self.assertEqual(v["branch"], "knowledge_shift")

    def test_training_neither(self):
        self._taxes([{"retest": "R1", "loop": 4, "raw_score": 60, "tax_pp": 12.0}])
        code, v = self._verdict()
        self.assertEqual(v["branch"], "training")

    def test_cli_override_pass_line(self):
        self._taxes([{"retest": "R1", "loop": 4, "raw_score": 78, "tax_pp": 4.2}])
        code, v = self._verdict("--pass-line", "90")
        self.assertEqual(v["branch"], "training")

    def test_no_retest_fails(self):
        code, _ = self._verdict()
        self.assertEqual(code, 1)

    def test_missing_pass_line_fails(self):
        (self.ns / "model.json").write_text(json.dumps({
            "exam": "demo",
            "stats": {"error_band_pp": 2.5},
        }), encoding="utf-8")
        self._taxes([{"retest": "R1", "loop": 4, "raw_score": 78, "tax_pp": 4.2}])
        code, _ = self._verdict()
        self.assertEqual(code, 1)

if __name__ == "__main__":
    unittest.main()
