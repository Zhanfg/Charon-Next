import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("gate",Path(__file__).with_name("audit-pjz110-202-boot.py"))
g=importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

class StockProfile(unittest.TestCase):
    def test_profile(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            elf=b"\x7fELF\x02\x01"+b"x"*10+b"\x01\x00\xb7\x00"+b"x"*44
            for n in (g.NFC,g.TMS,g.PMIC,g.DEBUG):
                (p/n).write_bytes(elf)
            (p/"modules.load").write_text("\n".join((g.TMS,g.NFC,g.DEBUG))+"\n")
            (p/"k618_batch.load").write_text(g.PMIC+"\n")
            good=f"/lib/modules/{g.TMS}: /lib/modules/{g.NFC}\n{g.PMIC}: {g.DEBUG}\n"
            (p/"modules.dep").write_text(good)
            run=lambda *args:"0xabcddcba get_nfc_id\n"
            result=g.evaluate(p,run)
            self.assertTrue(result["readiness_checks_passed"],result)
            self.assertFalse(result["flashable"])
            for name, content, expected in [
                ("modules.load",g.DEBUG+"\n","expected stock first-stage root"),
                ("k618_batch.load",g.ALTERNATE+"\n","expected exact stock late-stage root"),
                ("modules.dep",f"{g.PMIC}:\n","missing exact dependency"),
                (g.ALTERNATE,"bad alternate","unresolved competing PM8008")
            ]:
                path=p/name
                prev=path.read_bytes() if path.exists() else None
                path.write_text(content)
                try:
                    result=g.evaluate(p,run)
                    self.assertFalse(result["readiness_checks_passed"])
                    self.assertTrue(any(expected in e for e in result["errors"]),result)
                finally:
                    if prev is None: path.unlink()
                    else: path.write_bytes(prev)
            result=g.evaluate(p,lambda *args:"0xaabbccdd get_nfc_id\n" if args[1]=="--show-exports" else "0x11223344 get_nfc_id\n")
            self.assertFalse(result["readiness_checks_passed"])
            self.assertIn("candidate TMS get_nfc_id import must match its own NFC export CRC",result["errors"])

if __name__=="__main__":
    unittest.main()
