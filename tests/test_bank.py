import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_bank():
    spec = importlib.util.spec_from_file_location("bank", ROOT / "scripts" / "bank.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def make_q(**over):
    q = {
        "id": "q-demo0001",
        "source": {"type": "generated", "origin": "batch-1", "license_note": ""},
        "stem": "Which option BEST describes prompt caching?",
        "options": {"A": "a", "B": "b", "C": "c", "D": "d"},
        "claimed_answer": "B",
        "evidence": "docs: prompt caching reduces cost for repeated prefixes.",
        "validity_tier": "unverified",
        "layer_tags": ["L1"],
        "difficulty": "medium",
        "compensated_version": None,
        "polluted": False,
        "used_in": [],
    }
    q.update(over)
    return q

class TestValidate(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()

    def test_valid_question_passes(self):
        self.assertEqual(self.bank.validate_question(make_q()), [])

    def test_missing_field_fails(self):
        q = make_q(); del q["stem"]
        self.assertTrue(any("stem" in e for e in self.bank.validate_question(q)))

    def test_bad_tier_fails(self):
        errs = self.bank.validate_question(make_q(validity_tier="gold"))
        self.assertTrue(any("validity_tier" in e for e in errs))

    def test_answer_not_in_options_fails(self):
        errs = self.bank.validate_question(make_q(claimed_answer="E"))
        self.assertTrue(any("claimed_answer" in e for e in errs))

    def test_generated_requires_evidence(self):
        errs = self.bank.validate_question(make_q(evidence=""))
        self.assertTrue(any("evidence" in e for e in errs))

    def test_generated_cannot_be_official(self):
        errs = self.bank.validate_question(make_q(validity_tier="official"))
        self.assertTrue(any("official" in e for e in errs))

class TestPoolIO(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_routes_by_source_type(self):
        qs = [make_q(id="q-gen1"),
              make_q(id="q-imp1", source={"type": "imported", "origin": "web", "license_note": "local-only"},
                     evidence="")]
        self.bank.save_pool(self.ns, qs)
        gen = (self.ns / "bank" / "generated.jsonl").read_text()
        imp = (self.ns / "bank" / "imported.jsonl").read_text()
        self.assertIn("q-gen1", gen)
        self.assertIn("q-imp1", imp)
        self.assertEqual(len(self.bank.load_pool(self.ns)), 2)

class TestAdd(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _add(self, qs):
        f = self.ns / "in.json"
        f.write_text(json.dumps(qs), encoding="utf-8")
        return self.bank.main(["add", "--ns", str(self.ns), "--file", str(f)])

    def test_add_assigns_id_and_persists(self):
        q = make_q(); del q["id"]
        self.assertEqual(self._add([q]), 0)
        pool = self.bank.load_pool(self.ns)
        self.assertEqual(len(pool), 1)
        self.assertTrue(pool[0]["id"].startswith("q-"))

    def test_add_skips_duplicate_stem(self):
        self.assertEqual(self._add([make_q()]), 0)
        self.assertEqual(self._add([make_q(id="q-other")]), 0)
        self.assertEqual(len(self.bank.load_pool(self.ns)), 1)

    def test_add_rejects_invalid(self):
        self.assertEqual(self._add([make_q(validity_tier="gold")]), 1)
        self.assertEqual(len(self.bank.load_pool(self.ns)), 0)

    def test_validate_cmd_accepts_missing_id_like_add(self):
        q = make_q(); del q["id"]
        f = self.ns / "v.json"
        f.write_text(json.dumps([q]), encoding="utf-8")
        code = self.bank.main(["validate", "--ns", str(self.ns), "--file", str(f)])
        self.assertEqual(code, 0)

class TestSample(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        qs = [make_q(id=f"q-v{i}", validity_tier="verified", layer_tags=["L2"])
              for i in range(3)]
        qs += [make_q(id="q-pol", validity_tier="verified", polluted=True),
               make_q(id="q-unv", validity_tier="unverified", layer_tags=["L3"])]
        self.bank.save_pool(self.ns, qs)

    def tearDown(self):
        self.tmp.cleanup()

    def _sample(self, *extra):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.bank.main(["sample", "--ns", str(self.ns), *extra])
        return code, buf.getvalue()

    def test_review_excludes_polluted_and_unverified(self):
        code, out = self._sample("--purpose", "review", "--count", "3", "--seed", "1")
        ids = {q["id"] for q in json.loads(out)}
        self.assertEqual(code, 0)
        self.assertEqual(ids, {"q-v0", "q-v1", "q-v2"})

    def test_review_insufficient_fails(self):
        code, _ = self._sample("--purpose", "review", "--count", "4")
        self.assertEqual(code, 1)

    def test_practice_pool_and_layer_filter(self):
        code, out = self._sample("--purpose", "practice", "--count", "5", "--layer", "L3")
        self.assertEqual(code, 0)
        self.assertEqual([q["id"] for q in json.loads(out)], ["q-unv"])

class TestStateTransitions(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        self.bank.save_pool(self.ns, [
            make_q(id="q-a", validity_tier="verified"),
            make_q(id="q-b", validity_tier="unverified"),
            make_q(id="q-noev", validity_tier="unverified",
                   source={"type": "imported", "origin": "web", "license_note": ""},
                   evidence=""),
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def _get(self, qid):
        return {q["id"]: q for q in self.bank.load_pool(self.ns)}[qid]

    def test_pollute_marks_and_records_context(self):
        code = self.bank.main(["pollute", "--ns", str(self.ns),
                               "--ids", "q-a,q-b", "--context", "R4"])
        self.assertEqual(code, 0)
        self.assertTrue(self._get("q-a")["polluted"])
        self.assertIn("R4", self._get("q-b")["used_in"])

    def test_pollute_unknown_id_fails(self):
        code = self.bank.main(["pollute", "--ns", str(self.ns),
                               "--ids", "q-zzz", "--context", "R4"])
        self.assertEqual(code, 1)

    def test_flag_demotes_and_notes(self):
        self.bank.main(["flag", "--ns", str(self.ns), "--id", "q-a",
                        "--note", "答案存疑，送仲裁"])
        q = self._get("q-a")
        self.assertEqual(q["validity_tier"], "unverified")
        self.assertEqual(q["flags"][0]["note"], "答案存疑，送仲裁")

    def test_promote_requires_evidence(self):
        self.assertEqual(self.bank.main(
            ["promote", "--ns", str(self.ns), "--id", "q-noev", "--by", "盲解"]), 1)
        code = self.bank.main(
            ["promote", "--ns", str(self.ns), "--id", "q-b", "--by", "盲解＋引文檢查"])
        self.assertEqual(code, 0)
        q = self._get("q-b")
        self.assertEqual(q["validity_tier"], "verified")
        self.assertEqual(q["verification"]["by"], "盲解＋引文檢查")

    def test_set_comp_requires_calibration_pass(self):
        good = {"stem": "翻譯後題幹", "calibration":
                {"leak_check": "pass", "equivalence_check": "pass"}}
        bad = {"stem": "x", "calibration":
               {"leak_check": "fail", "equivalence_check": "pass"}}
        f = self.ns / "comp.json"
        f.write_text(json.dumps(bad), encoding="utf-8")
        self.assertEqual(self.bank.main(
            ["set-comp", "--ns", str(self.ns), "--id", "q-a", "--file", str(f)]), 1)
        f.write_text(json.dumps(good), encoding="utf-8")
        self.assertEqual(self.bank.main(
            ["set-comp", "--ns", str(self.ns), "--id", "q-a", "--file", str(f)]), 0)
        self.assertEqual(self._get("q-a")["compensated_version"]["stem"], "翻譯後題幹")

class TestStats(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        qs = [make_q(id=f"q-v{i}", validity_tier="verified") for i in range(5)]
        qs += [make_q(id="q-pol", validity_tier="verified", polluted=True),
               make_q(id="q-unv", validity_tier="unverified", layer_tags=["L3"])]
        self.bank.save_pool(self.ns, qs)

    def tearDown(self):
        self.tmp.cleanup()

    def test_stats_json(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.bank.main(["stats", "--ns", str(self.ns),
                                   "--per-retest", "4", "--json"])
        self.assertEqual(code, 0)
        s = json.loads(buf.getvalue())
        self.assertEqual(s["total"], 7)
        self.assertEqual(s["review_eligible"], 5)
        self.assertEqual(s["by_tier"]["verified"], 6)
        self.assertEqual(s["by_layer"]["L3"], 1)
        self.assertEqual(s["remaining_retests"], 1)
        self.assertIn("耗竭預警", s["warning"])

if __name__ == "__main__":
    unittest.main()
