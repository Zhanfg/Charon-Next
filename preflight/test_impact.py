import unittest
import tempfile
from pathlib import Path
from impact import plan_targets, relative, check_patch

class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)
        (self.root/"x.c").write_text("int foo(void) { return 0; }\nEXPORT_SYMBOL(foo);\n")
        self.item={"object":"x.o","config":"CONFIG_X","required":True,"required_definitions":["foo"]}
    def test_select(self):
        a,b=plan_targets(self.root,{"CONFIG_X":"m"},[self.item])
        self.assertEqual(a[0]["export_declarations"],["foo"])
        self.assertEqual(b,[])
    def test_required_disabled(self):
        with self.assertRaises(ValueError):plan_targets(self.root,{},[self.item])
    def test_optional_disabled(self):
        items=[self.item,{"object":"y.o","config":"CONFIG_Y"}]
        a,b=plan_targets(self.root,{"CONFIG_X":"y"},items)
        self.assertEqual(b[0]["value"],"n")
    def test_missing_export(self):
        with self.assertRaises(ValueError):plan_targets(self.root,{"CONFIG_X":"y"},[{**self.item,"required_definitions":["bar"]}])
    def test_escape(self):
        with self.assertRaises(ValueError):relative("../a.o",".o")
    def test_duplicate(self):
        with self.assertRaises(ValueError):plan_targets(self.root,{"CONFIG_X":"y"},[self.item,self.item])
    def test_patch_applicability(self):
        p=self.root/"test.patch"
        p.write_text("diff --git a/x.c b/x.c\n--- a/x.c\n+++ b/x.c\n@@ -1,2 +1,2 @@\n-int foo(void) { return 0; }\n+int foo(void) { return 1; }\n EXPORT_SYMBOL(foo);\n")
        self.assertTrue(check_patch(self.root,p)["pass"])
        self.assertIn("return 0",(self.root/"x.c").read_text())
        (self.root/"x.c").write_text("different\n")
        self.assertFalse(check_patch(self.root,p)["pass"])
if __name__=="__main__":unittest.main()
