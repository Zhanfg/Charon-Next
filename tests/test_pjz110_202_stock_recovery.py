import hashlib
import os
from pathlib import Path
import runpy
import tempfile
import unittest

M=runpy.run_path(str(Path(__file__).parents[1]/"scripts/verify-pjz110-202-stock-recovery.py"))
V=M["verify"]
BOOT=b"ANDROID!boot-reference"
VENDOR=b"VNDRBOOTvendor-reference"
INIT=b"ANDROID!init-reference"


class RecoveryBytesTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.files={"boot.img":BOOT,"vendor_boot.img":VENDOR,"init_boot.img":INIT}
        self.specs={n:(len(b),hashlib.sha256(b).hexdigest(),b[:8]) for n,b in self.files.items()}
        for file,data in self.files.items():
            (self.root/file).write_bytes(data)

    def verify(self):
        return V(self.root,self.specs)

    def test_known_bytes_only(self):
        r=self.verify()
        self.assertTrue(r["offline_stock_image_bytes_verified"])
        self.assertFalse(r["connected_device_inspected"])
        self.assertFalse(r["recovery_path_tested"])
        self.assertFalse(r["flashable"])

    def test_same_length_tamper_and_rename(self):
        (self.root/"boot.img").write_bytes(BOOT[:-1]+b"X")
        (self.root/"vendor_boot.img").write_bytes(b"ANDROID!"+VENDOR[8:])
        r=self.verify()
        self.assertFalse(r["offline_stock_image_bytes_verified"])
        self.assertEqual(r["images"]["boot.img"]["status"],"digest_mismatch")
        self.assertEqual(r["images"]["vendor_boot.img"]["status"],"header_mismatch")

    def test_symlink_and_fifo(self):
        (self.root/"vendor_boot.img").unlink()
        (self.root/"vendor_boot.img").symlink_to(self.root/"boot.img")
        (self.root/"init_boot.img").unlink()
        os.mkfifo(self.root/"init_boot.img")
        r=self.verify()
        self.assertEqual(r["images"]["vendor_boot.img"]["status"],"unavailable_or_unsafe")
        self.assertEqual(r["images"]["init_boot.img"]["status"],"not_regular")

    def test_missing_and_truncated_partition(self):
        (self.root/"boot.img").unlink()
        (self.root/"init_boot.img").write_bytes(INIT[:-1])
        r=self.verify()
        self.assertEqual(r["images"]["boot.img"]["status"],"missing")
        self.assertEqual(r["images"]["init_boot.img"]["status"],"size_mismatch")

    def test_root_symlink_rejected(self):
        child=self.root/"real"
        child.mkdir()
        alias=self.root/"alias"
        alias.symlink_to(child,target_is_directory=True)
        with self.assertRaises(OSError):
            V(alias,self.specs)
