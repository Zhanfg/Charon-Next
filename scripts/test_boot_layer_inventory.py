import hashlib
import tempfile
import unittest
from pathlib import Path

from boot_layer_inventory import inspect, modname, sample


class LayoutTests(unittest.TestCase):
    def fixture(self, temp, dep):
        d = Path(temp)
        for name in ("sched-walt.ko", "close.ko", "k618_load.ko"):
            (d / name).touch()
        (d / "modules.builtin").write_text("")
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

    def test_duplicate_identity_preserves_raw_load_and_dep_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.fixture(tmp, "k618_load.ko:\nclose.ko: /lib/modules/sched_walt.ko\n"
                                  "sched-walt.ko:\nsched_walt.ko:\n")
            (d / "sched-walt.ko").write_bytes(b"left")
            (d / "sched_walt.ko").write_bytes(b"right")
            (d / "modules.load").write_text("sched-walt.ko\n")
            report = inspect(d)
            self.assertEqual(report["packaged_module_files"], 4)
            collisions = report["duplicate_packaged_details"]["sched_walt.ko"]
            left, right = collisions["candidates"]
            self.assertEqual(collisions["file_count"], 2)
            self.assertEqual(left["sha256"], hashlib.sha256(b"left").hexdigest())
            self.assertEqual(right["sha256"], hashlib.sha256(b"right").hexdigest())
            self.assertEqual((left["first_stage_entries"], right["first_stage_entries"]), (1, 0))
            self.assertEqual((left["dependency_references"], right["dependency_references"]), (0, 1))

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

    def test_builtin_is_a_provider_not_a_missing_module(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.fixture(t, "k618_load.ko:\nclose.ko: drm_display_helper.ko absent.ko\nsched-walt.ko:\n")
            (d / "modules.builtin").write_text("kernel/drivers/gpu/drm/drm_display_helper.ko\n")
            (d / "first-stage-missing.txt").write_text("tcsrcc-tuna.ko\n")
            (d / "second-stage-missing.txt").write_text(
                "drm_display_helper.ko\ngovernor_msm_adreno_tz.ko\n")
            report = inspect(d, d)
            self.assertEqual(report["missing_from_load_closure"]["sample"], ["absent.ko"])
            self.assertEqual(report["builtin_providers_in_load_closure"]["sample"],
                             ["drm_display_helper.ko"])
            self.assertEqual(report["stock_omissions"]["second"]["provided_by_kernel"]["sample"],
                             ["drm_display_helper.ko"])
            self.assertEqual(report["stock_omissions"]["second"]["not_in_layer_or_builtin"]["sample"],
                             ["governor_msm_adreno_tz.ko"])

    def test_tracked_distinguishes_held_from_batch_and_dependency(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.fixture(t, "k618_load.ko:\nclose.ko: /lib/modules/sched-walt.ko\n"
                                "sched-walt.ko:\n")
            (d / "held.ko").touch()
            tracked = ("close.ko", "sched-walt.ko", "held.ko", "absent.ko")
            report = inspect(d, tracked=tracked)["tracked_modules"]
            self.assertEqual(report["close.ko"]["second_stage_entries"], 1)
            self.assertEqual(report["close.ko"]["dependencies_per_depmod"]["sample"],
                             ["sched_walt.ko"])
            self.assertEqual(report["sched_walt.ko"]["first_stage_entries"], 0)
            self.assertEqual(report["sched_walt.ko"]["second_stage_entries"], 0)
            self.assertTrue(report["sched_walt.ko"]["reachable_in_static_load_closure"])
            self.assertFalse(report["held.ko"]["reachable_in_static_load_closure"])
            self.assertEqual(report["held.ko"]["files"]["sample"], ["held.ko"])
            self.assertEqual(report["absent.ko"]["files"]["count"], 0)

    def test_exact_closure_does_not_guess_hyphen_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.fixture(tmp, "k618_load.ko: close.ko\nclose.ko: sched_walt.ko\n"
                                  "sched-walt.ko:\n")
            report = inspect(d)["exact_filename_closure"]
            early = report["first_stage"]
            self.assertEqual(early["packaged"]["sample"], ["close.ko", "k618_load.ko"])
            self.assertEqual(early["normalized_spelling_only"]["sample"], ["sched_walt.ko"])
            self.assertEqual(report["second_stage_roots_reached_from_first"]["sample"],
                             ["close.ko"])
            self.assertEqual(report["second_stage"]["packaged"]["sample"], ["close.ko"])

    def test_exact_duplicate_rows_are_not_traversed_as_one_guess(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.fixture(tmp, "k618_load.ko: add.ko\nk618_load.ko: gone.ko\n"
                                  "close.ko: sched-walt.ko\n")
            report = inspect(d)["exact_filename_closure"]
            self.assertEqual(report["first_stage"]["ambiguous_exact_dependency_rows"]["sample"],
                             ["k618_load.ko"])
            self.assertEqual(report["first_stage"]["missing_exact_file"]["count"], 0)
            self.assertEqual(report["second_stage"]["without_exact_dependency_row"]["sample"],
                             ["sched-walt.ko"])

    def test_exact_closure_distinguishes_builtin_spelling(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.fixture(tmp, "k618_load.ko: gpu-name.ko gpu_name.ko missing.ko\nclose.ko:\n")
            (d / "modules.builtin").write_text("kernel/gpu-name.ko\n")
            report = inspect(d)["exact_filename_closure"]["first_stage"]
            self.assertEqual(report["builtin_providers"]["sample"], ["gpu-name.ko"])
            self.assertEqual(report["normalized_spelling_only"]["sample"], ["gpu_name.ko"])
            self.assertEqual(report["missing_exact_file"]["sample"], ["missing.ko"])
