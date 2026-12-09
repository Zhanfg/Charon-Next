import tempfile
import unittest
from pathlib import Path
from runner import config_gate, read_config, environment

class Gates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
    def f(self, name, text):
        p = self.root / name
        p.write_text(text)
        return p
    def test_canonical(self):
        a = self.f("a", "CONFIG_X=y\nCONFIG_Y=m\n")
        b = self.f("b", a.read_text())
        self.assertTrue(config_gate(a,b,a,b)["pass"])
    def test_order_only_rejected(self):
        a = self.f("a", "CONFIG_X=y\nCONFIG_Y=m\n")
        b = self.f("b", "CONFIG_Y=m\nCONFIG_X=y\n")
        result = config_gate(a,b,a,b)
        self.assertEqual(result["source_state"],"ordering_or_format_only")
        self.assertFalse(result["pass"])
        self.assertEqual(result["roundtrip_delta"],{})
    def test_semantic_change(self):
        a = self.f("a", "CONFIG_X=y\n")
        b = self.f("b", "CONFIG_X=m\n")
        self.assertFalse(config_gate(a,b,a,b)["pass"])
    def test_roundtrip_drift(self):
        a = self.f("a", "CONFIG_X=y\n")
        b = self.f("b", "CONFIG_X=y\nCONFIG_Y=m\n")
        self.assertFalse(config_gate(a,b)["pass"])
    def test_duplicate(self):
        p = self.f("a", "CONFIG_X=y\n# CONFIG_X is not set\n")
        with self.assertRaises(ValueError):read_config(p)
    def test_missing_tool(self):
        self.assertFalse(environment(self.root,0,["charon-preflight-nonexistent-tool"])["pass"])
    def test_space_gate(self):
        self.assertFalse(environment(self.root,10**8,[])["pass"])
if __name__ == "__main__":unittest.main()
