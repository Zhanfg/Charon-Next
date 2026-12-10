import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("profile",Path(__file__).with_name("stage-pjz110-202-boot.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class PM8008(unittest.TestCase):
    def test_variant(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)
            for name in (m.PMIC,m.DEBUG,m.ALT):
                (d/name).write_text(name)
            def query(_cli,_f,field,path):
                name=Path(path).name
                if field=="name":
                    return "debug_regulator" if name==m.DEBUG else "qcom_pm8008_regulator"
                if field=="depends":
                    return "debug-regulator" if name==m.PMIC else ""
                if field=="alias":
                    return "platform:pm8008-regulator" if name==m.ALT else ""
                if field=="vermagic":
                    return "6.18.X SMP preempt modversions aarch64"
                raise AssertionError(field)
            with self.assertRaises(ValueError):
                m.select(d,lambda *a:"" if a[2]=="depends" else query(*a))
            self.assertTrue((d/m.ALT).is_file())
            with self.assertRaises(ValueError):
                m.select(d,lambda *a:"platform:unexpected" if a[2]=="alias" else query(*a))
            self.assertTrue((d/m.ALT).is_file())
            r=m.select(d,query)
            self.assertEqual(r["retained"],m.PMIC)
            self.assertEqual(r["removed_from_temporary_layer"]["filename"],m.ALT)
            self.assertFalse(r["flashable"])
            self.assertFalse((d/m.ALT).exists())
            self.assertTrue((d/m.PMIC).is_file())
            self.assertIsNone(m.select(d,query)["removed_from_temporary_layer"])

if __name__=="__main__":
    unittest.main()
