import tempfile
import unittest
from pathlib import Path

from boot_layer_inventory import inspect, modname, sample


class LayoutTests(unittest.TestCase):
    def fixture(self, temp, dep):
        d = Path(temp)
        for name in ("sched-walt.ko", "close.ko", "k618_load.ko"):
            (d / name).touch()
        (d / "modules.load").write_text("k618_load.ko\n")
        (d / "k618_batch.load").write_text("close.ko\n")
        (d / "modules.dep").write_text(dep)
        return d

    def test_dependency_alias_and_cycle(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.fixture(t, "k618_load.ko:\nclose.ko: /lib/modules/sched_walt.ko\n"
                                "sched-walt.ko: close.ko\n")
            report = inspect(d)
            self.assertEqual(report["reachable_packaged_modules"], 3)
            self.assertEqual(report["missing_from_load_closure"]["count"], 0)

    def test_missing_dependency_and_duplicates(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.fixture(t, "k618_load.ko:\nclose.ko: sched-walt.ko\nclose.ko:\n"
                                "sched_walt.ko: missing.ko\n")
            (d / "sched_walt.ko").touch()
            report = inspect(d)
            self.assertEqual(report["packaged_modules"], 3)
            self.assertEqual(report["missing_from_load_closure"]["sample"], ["missing.ko"])
            self.assertEqual(report["duplicate_packaged_names"]["sample"], ["sched_walt.ko"])
            self.assertEqual(report["duplicate_dep_rows"]["sample"], ["close.ko"])

    def test_no_path_escape_and_bounded_report(self):
        with self.assertRaises(ValueError):
            modname("/lib/modules/../outside.ko")
        info = sample(f"x{i}" for i in range(1000))
        self.assertEqual(info["count"], 1000)
        self.assertEqual(len(info["sample"]), 64)

    def test_symlink_does_not_count_as_packaged(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.fixture(t, "k618_load.ko:\nclose.ko: indirect.ko\nsched-walt.ko:\n")
            (d / "indirect.ko").symlink_to(d / "sched-walt.ko")
            self.assertEqual(inspect(d)["missing_from_load_closure"]["sample"], ["indirect.ko"])
