"""'Often hired with' cases. Run: python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from mixes import partners, role


def e(f, r, c, a, ds=1, ok=1, **kw):
    return dict(f=f, r=r, c=c, a=a, ds=ds, ok=ok, **kw)


class Mixes(unittest.TestCase):
    def test_partners(self):
        eng = [e(0, 1, "A", 9000), e(1, 1, "A", 6000), e(2, 1, "A", 1000),      # firm 2 under $5K: not on the team
               e(0, 2, "B", 9000, ok=0), e(1, 2, "B", 9000, ok=0),
               e(0, 3, "C", 9000), e(2, 3, "C", 9000, ds=0),                      # Republican campaign: left out
               e(0, 4, "PAC", 9000, role="for", t="X"), e(2, 4, "PAC", 9000, role="for", t="X")]   # PAC: left out
        p = partners(eng)
        self.assertEqual(p[0], [[1, 2, 1]])
        self.assertEqual(p[1], [[0, 2, 1]])
        self.assertNotIn(2, p)

    def test_role(self):
        self.assertEqual(role([("Polling", 5000), ("General consulting", 3000)]), "poll")
        self.assertEqual(role([("DIRECT MAIL", 100), ("TV MEDIA BUY", 900)]), "media")
        self.assertIsNone(role([("", 100)]))


if __name__ == "__main__":
    unittest.main()
