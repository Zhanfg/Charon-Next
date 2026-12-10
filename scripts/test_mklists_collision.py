import subprocess
import sys
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("mklists.py")

class BootListCollisions(unittest.TestCase):
    def build(self, first="", late="", deps="", both=True, held=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rd, stock, report = (root/name for name in ("rd", "stock", "report"))
            rd.mkdir()
            stock.mkdir()
            for name in ["k618_load.ko", "debug-regulator.ko", "qcom_pm8008-regulator.ko"]:
                (rd/name).touch()
            if both:
                (rd/"qcom-pm8008-regulator.ko").touch()
            files={"first_stage.load":first, "vendor_dlkm.load":late,
                   "system_dlkm.load":"", "modules.blocklist":""}
            for path, value in files.items():
                (stock/path).write_text(value)
            (rd/"modules.dep").write_text(deps)
            argv=[sys.executable, str(SCRIPT), str(rd), str(stock), str(report)]
            if held:
                new=root/"new"
                new.write_text("qcom_pm8008-regulator.ko\n")
                argv.extend([str(new),"hold"])
            child=subprocess.run(argv, capture_output=True, text=True)
            return child,{f.name:f.read_text() for f in rd.glob("*.load")}

    def test_active_collision_fails_before_emitting(self):
        for first, late, deps in [
            ("qcom_pm8008-regulator.ko\n","",""),
            ("","qcom_pm8008-regulator.ko\n",""),
            ("debug-regulator.ko\n","","debug-regulator.ko: qcom_pm8008-regulator.ko\n")
        ]:
            with self.subTest(first=first, late=late, deps=deps):
                r, lists = self.build(first,late,deps)
                self.assertEqual(r.returncode,2)
                self.assertIn("qcom-pm8008-regulator.ko, qcom_pm8008-regulator.ko",r.stderr)
                self.assertEqual(lists,{})

    def test_unique_provider_preserves_exact_name(self):
        r, lists = self.build(late="qcom_pm8008-regulator.ko\n", both=False)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(lists["k618_batch.load"],"qcom_pm8008-regulator.ko\n")

    def test_packaged_but_held(self):
        r, lists = self.build(late="qcom_pm8008-regulator.ko\n", held=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(lists["k618_batch.load"],"")

if __name__ == "__main__":
    unittest.main()
