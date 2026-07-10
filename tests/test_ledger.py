import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_ledger():
    spec = importlib.util.spec_from_file_location("ledger", ROOT / "scripts" / "ledger.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

class LedgerCase(unittest.TestCase):
    def setUp(self):
        self.mod = load_ledger()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _log(self, kind, rec):
        f = self.ns / "rec.json"
        f.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        return self.mod.main(["log", "--ns", str(self.ns), "--kind", kind, "--file", str(f)])

    def _lines(self, fname):
        f = self.ns / fname
        if not f.exists():
            return []
        return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]

class TestLog(LedgerCase):
    def test_error_record_appended_with_date(self):
        code = self._log("error", {"loop": 3, "qid": "q-1", "layer": "L3"})
        self.assertEqual(code, 0)
        rows = self._lines("errors.jsonl")
        self.assertEqual(rows[0]["layer"], "L3")
        self.assertIn("at", rows[0])

    def test_error_missing_field_fails(self):
        code = self._log("error", {"loop": 3, "qid": "q-1"})
        self.assertEqual(code, 1)
        self.assertEqual(self._lines("errors.jsonl"), [])

    def test_loop_record_computes_delta(self):
        code = self._log("loop", {"loop": 3, "target_layer": "L3",
                                  "pre_error_rate": 40, "post_error_rate": 25,
                                  "n_pre": 10, "n_post": 10})
        self.assertEqual(code, 0)
        rows = self._lines("loop-ledger.jsonl")
        self.assertEqual(rows[0]["delta_pp"], 15)

    def test_tax_record_computes_tax(self):
        code = self._log("tax", {"retest": "R0", "loop": 0,
                                 "raw_score": 57.5, "comp_score": 75.8, "n": 40})
        self.assertEqual(code, 0)
        rows = self._lines("tax-curve.jsonl")
        self.assertAlmostEqual(rows[0]["tax_pp"], 18.3, places=5)

    def test_gap_goes_to_knowledge_gaps(self):
        code = self._log("gap", {"loop": 2, "qid": "q-9", "topic": "rate limiting"})
        self.assertEqual(code, 0)
        self.assertEqual(self._lines("knowledge-gaps.jsonl")[0]["topic"], "rate limiting")

    def test_unknown_kind_fails(self):
        with self.assertRaises(SystemExit):  # argparse choices error
            self._log("banana", {"loop": 1})

if __name__ == "__main__":
    unittest.main()
