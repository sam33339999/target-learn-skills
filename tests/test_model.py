import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_model_mod():
    spec = importlib.util.spec_from_file_location("model", ROOT / "scripts" / "model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def make_model(**over):
    m = {
        "exam": "claude-certified-architect-foundations",
        "weakness": "英文題幹解碼在漏分",
        "compensator": {
            "name": "翻譯",
            "conditions": {
                "equal_knowledge": {"passed": True, "note": "翻譯不改變答對所需知識"},
                "mechanical": {"passed": True, "note": "任何題都能穩定翻譯"},
                "fadeable": {"passed": True, "note": "全翻譯→術語標注→裸考"},
                "orthogonal": {"passed": True, "note": "逐層檢查：翻譯不代勞 L1–L4 任一訓練標的"},
            },
        },
        "layers": [
            {"id": "L1", "name": "術語層", "mechanism": "英文標籤接不上已知概念",
             "training": "重貼標籤＋間隔重複", "integration": False},
            {"id": "L2", "name": "題幹句式層", "mechanism": "邏輯運算子讀漏",
             "training": "句式封閉集合窮盡", "integration": False},
            {"id": "L3", "name": "選項辨析層", "mechanism": "近義干擾項分不出",
             "training": "干擾項配對訓練", "integration": False},
            {"id": "L4", "name": "速度整合層", "mechanism": "限時下崩潰",
             "training": "限時套題＋鷹架撤除", "integration": True},
        ],
        "stats": {"min_retest_n": 40, "error_band_pp": 2.5,
                  "delta_zero_pp": 2.0, "knowledge_floor_pct": 20},
    }
    m.update(over)
    return m

class TestCheckModel(unittest.TestCase):
    def setUp(self):
        self.mod = load_model_mod()

    def test_valid_model_passes(self):
        self.assertEqual(self.mod.check_model(make_model()), [])

    def test_missing_stats_param_fails(self):
        m = make_model()
        del m["stats"]["error_band_pp"]
        errs = self.mod.check_model(m)
        self.assertTrue(any("error_band_pp" in e for e in errs))

    def test_orthogonal_not_passed_fails(self):
        m = make_model()
        m["compensator"]["conditions"]["orthogonal"]["passed"] = False
        errs = self.mod.check_model(m)
        self.assertTrue(any("正交" in e for e in errs))

    def test_condition_without_note_fails(self):
        m = make_model()
        m["compensator"]["conditions"]["mechanical"]["note"] = ""
        errs = self.mod.check_model(m)
        self.assertTrue(any("note" in e for e in errs))

    def test_integration_must_be_last(self):
        m = make_model()
        m["layers"][0]["integration"] = True
        m["layers"][-1]["integration"] = False
        errs = self.mod.check_model(m)
        self.assertTrue(any("整合層" in e for e in errs))

    def test_too_few_layers_fails(self):
        m = make_model()
        m["layers"] = m["layers"][:2]
        errs = self.mod.check_model(m)
        self.assertTrue(any("3–5" in e for e in errs))

    def test_duplicate_layer_id_fails(self):
        m = make_model()
        m["layers"][1]["id"] = "L1"
        errs = self.mod.check_model(m)
        self.assertTrue(any("重複" in e for e in errs))

class TestCheckCmd(unittest.TestCase):
    def setUp(self):
        self.mod = load_model_mod()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, m):
        f = self.dir / "model.json"
        f.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        return f

    def test_check_cmd_exit_codes(self):
        f = self._write(make_model())
        self.assertEqual(self.mod.main(["check", "--file", str(f)]), 0)
        bad = make_model(exam="")
        f = self._write(bad)
        self.assertEqual(self.mod.main(["check", "--file", str(f)]), 1)

class TestInit(unittest.TestCase):
    def setUp(self):
        self.mod = load_model_mod()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.ns = self.dir / "ns"

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, m):
        f = self.dir / "model.json"
        f.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        return f

    def test_init_creates_card_and_assets(self):
        f = self._write(make_model())
        code = self.mod.main(["init", "--ns", str(self.ns), "--file", str(f)])
        self.assertEqual(code, 0)
        self.assertTrue((self.ns / "model.json").exists())
        md = (self.ns / "model.md").read_text(encoding="utf-8")
        self.assertIn("弱點模型卡", md)
        self.assertIn("L4", md)
        self.assertIn("±2.5pp", md)
        for a in self.mod.ASSET_FILES:
            self.assertTrue((self.ns / a).exists(), a)

    def test_init_refuses_double_init(self):
        f = self._write(make_model())
        self.assertEqual(self.mod.main(["init", "--ns", str(self.ns), "--file", str(f)]), 0)
        self.assertEqual(self.mod.main(["init", "--ns", str(self.ns), "--file", str(f)]), 1)

    def test_init_refuses_invalid_model(self):
        m = make_model()
        del m["stats"]["min_retest_n"]
        f = self._write(m)
        self.assertEqual(self.mod.main(["init", "--ns", str(self.ns), "--file", str(f)]), 1)
        self.assertFalse(self.ns.exists())

if __name__ == "__main__":
    unittest.main()
