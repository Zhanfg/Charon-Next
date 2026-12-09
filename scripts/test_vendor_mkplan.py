"""Checks for pinned stock SM8750 NFC/eSE plan without switching any generic module."""
import pathlib
import subprocess
import sys
import tempfile
import unittest

PLANNER = pathlib.Path(__file__).with_name("vendor_mkplan.py")
PARTS = ("tms_common", "debuger/debuger", "debuger/logger", "debuger/checker",
         "nfc/nfc_common", "nfc/nfc_driver", "ese/ese_common", "ese/ese_driver")
TARGET = "obj-$(TMS_DEVICES) += tms_device_modules.o\n"
WANTED = "tms_device_modules.ko\n"
EXPECTED = ("msm8750/drivers/nfc/thn31|CONFIG_TMS_ESE_DEVICE "
            "CONFIG_TMS_NFC_DEVICE|tms_device_modules\n")


class StockTmsPlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.src = self.root / "msm8750/drivers/nfc/thn31"
        self.src.mkdir(parents=True)
        (self.src / "Makefile").write_text(TARGET)
        for part in PARTS:
            p = self.src / (part + ".c")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.touch()
        self.want = self.root / "want"
        self.want.write_text(WANTED)
        self.have = self.root / "have"
        self.have.mkdir()
        self.out = self.root / "plan"

    def run_plan(self):
        return subprocess.run([sys.executable, str(PLANNER), str(self.root),
                               str(self.want), str(self.have), str(self.out),
                               "msm8750"], capture_output=True, text=True)

    def test_stock_load_requests_both_features(self):
        res = self.run_plan()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.out.read_text(), EXPECTED)

    def test_do_not_add_to_an_unrelated_list(self):
        self.want.write_text("")
        self.assertEqual(self.run_plan().returncode, 0)
        self.assertEqual(self.out.read_text(), "")

    def test_do_not_replace_existing_module(self):
        (self.have / "tms_device_modules.ko").touch()
        self.assertEqual(self.run_plan().returncode, 0)
        self.assertEqual(self.out.read_text(), "")

    def test_refuse_incomplete_stock_source(self):
        (self.src / "ese/ese_driver.c").unlink()
        self.assertIn("source missing", self.run_plan().stderr)

    def test_refuse_changed_target(self):
        (self.src / "Makefile").write_text("obj-m += replacement.o\n")
        self.assertIn("target changed", self.run_plan().stderr)


if __name__ == "__main__":
    unittest.main()
