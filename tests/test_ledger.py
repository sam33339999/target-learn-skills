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

class TestClosedSet(LedgerCase):
    def _cs(self, action, *extra):
        return self.mod.main(["closed-set", "--ns", str(self.ns), action, *extra])

    def _state(self, eid):
        return {r["id"]: r for r in self._lines("closed-set.jsonl")}[eid]["state"]

    def test_add_touch_pass_promote_flow(self):
        self.assertEqual(self._cs("add", "--id", "e1", "--layer", "L2", "--label", "EXCEPT 句式"), 0)
        self.assertEqual(self._state("e1"), "未觸及")
        self._cs("touch", "--id", "e1", "--loop", "1")
        self.assertEqual(self._state("e1"), "訓練中")
        self._cs("pass", "--id", "e1", "--loop", "2")
        self.assertEqual(self._state("e1"), "短期通過")
        # 間隔不足：loop 3（gap=1 < 2）不得晉升
        self.assertEqual(self._cs("pass", "--id", "e1", "--loop", "3"), 1)
        self.assertEqual(self._state("e1"), "短期通過")
        # 間隔足夠：loop 4 晉升已內化
        self.assertEqual(self._cs("pass", "--id", "e1", "--loop", "4"), 0)
        self.assertEqual(self._state("e1"), "已內化")

    def test_fail_regresses_any_state(self):
        self._cs("add", "--id", "e2", "--layer", "L1", "--label", "provisioning")
        self._cs("pass", "--id", "e2", "--loop", "1")
        self._cs("pass", "--id", "e2", "--loop", "3")
        self.assertEqual(self._state("e2"), "已內化")
        self._cs("fail", "--id", "e2", "--loop", "5")
        self.assertEqual(self._state("e2"), "訓練中")

    def test_unknown_id_fails(self):
        self.assertEqual(self._cs("touch", "--id", "nope", "--loop", "1"), 1)

class TestStatus(LedgerCase):
    def _status(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.mod.main(["status", "--ns", str(self.ns), "--json"])
        self.assertEqual(code, 0)
        return json.loads(buf.getvalue())

    def test_aggregation(self):
        self.mod.main(["closed-set", "--ns", str(self.ns), "add",
                       "--id", "e1", "--layer", "L2", "--label", "x"])
        self.mod.main(["closed-set", "--ns", str(self.ns), "add",
                       "--id", "e2", "--layer", "L3", "--label", "y"])
        self.mod.main(["closed-set", "--ns", str(self.ns), "pass",
                       "--id", "e1", "--loop", "1"])
        self._log("error", {"loop": 1, "qid": "q-1", "layer": "L3"})
        self._log("error", {"loop": 1, "qid": "q-2", "layer": "L3"})
        s = self._status()
        self.assertEqual(s["closed_set"]["total"], 2)
        self.assertEqual(s["closed_set"]["by_state"]["短期通過"], 1)
        self.assertEqual(s["open_errors_by_layer"]["L3"], 2)
        self.assertIsNone(s["last_tax"])
        self.assertNotIn("stop_loss", s)

    def test_stop_loss_detection(self):
        (self.ns / "model.json").write_text(json.dumps(
            {"stats": {"delta_zero_pp": 2.0}}), encoding="utf-8")
        for loop, delta_pre, delta_post in [(5, 30, 29), (6, 29, 28.5)]:
            self._log("loop", {"loop": loop, "target_layer": "L3",
                               "pre_error_rate": delta_pre,
                               "post_error_rate": delta_post,
                               "n_pre": 10, "n_post": 10})
        s = self._status()
        self.assertEqual(s["stop_loss"]["layer"], "L3")
        self.assertEqual(s["last_loop"], 6)

if __name__ == "__main__":
    unittest.main()
