"""Host fixture tests for the isolated WALT status and inventory gate."""
import struct
import tempfile
import unittest
from pathlib import Path

from vendor_walt_gate import REQUIRED, inspect


def fixture(machine=183):
    ident = b"\x7fELF\x02\x01\x01" + bytes(9)
    header = struct.pack("<HHIQQQIHHHHHH", 1, machine, 1, 0, 0, 64,
                         0, 64, 0, 0, 64, 2, 1)
    return ident + header + bytes(128)


class WaltGateTests(unittest.TestCase):
    def test_healthy_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in REQUIRED:
                (d / name).write_bytes(fixture())
            self.assertTrue(inspect(0, d)["pass"])
            self.assertFalse(inspect(23, d)["pass"])
            self.assertEqual(inspect(23, d)["build_exit_code"], 23)

    def test_reject_missing_and_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / REQUIRED[0]).write_bytes(fixture())
            (d / REQUIRED[1]).touch()
            report = inspect(0, d)
            self.assertFalse(report["pass"])
            self.assertEqual(report["modules"], dict(zip(REQUIRED, (True, False, False))))

    def test_reject_invalid_geometry_and_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / REQUIRED[0]).write_bytes(fixture(machine=62))
            (d / REQUIRED[1]).write_bytes(fixture()[:-1])
            (d / REQUIRED[2]).write_bytes(b"not-an-elf")
            self.assertFalse(any(inspect(0, d)["modules"].values()))

    def test_reject_symlink_and_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            target = d / "file"
            target.write_bytes(fixture())
            (d / REQUIRED[0]).symlink_to(target)
            (d / REQUIRED[1]).mkdir()
            self.assertFalse(any(inspect(0, d)["modules"].values()))


if __name__ == "__main__":
    unittest.main()
