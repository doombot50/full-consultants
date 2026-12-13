"""Tying PAC spending to a race from the payment description. Run: python -m unittest discover tests"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from pacs import Mentions


def c(office, d, party="DEM", outcome="Elected"):
    return dict(office=office, date=d, outcome=outcome, party=party, vote_pct=50.0, party_office=False)


SOS = {
    "JOHN BEL EDWARDS": [c("Governor", "10/12/2019")],
    "EDDIE RISPONE": [c("Governor", "10/12/2019", "REP", "Defeated")],
    "ALAN SEABAUGH": [c("State Senator -- 31st Senatorial District", "10/14/2023", "REP")],
    "KIRK TALBOT": [c("State Senator -- 10th Senatorial District", "10/12/2019", "REP")],
    "CHAD TALBOT": [c("Jefferson Davis Parish Police Juror -- District 1", "10/12/2019")],
    "MACK CORMIER": [c("State Representative -- 105th Representative District", "10/12/2019")],
    "PAUL CORMIER": [c("Acadia Parish Police Juror -- District 2", "10/12/2019")],
    "SHARON WESTON BROOME": [c("Mayor-President -- Metro Council, City of Baton Rouge", "11/05/2024")],
    "TED JAMES": [c("Mayor-President -- Metro Council, City of Baton Rouge", "11/05/2024")],
}
PAID = date(2019, 9, 20)


class MentionsTest(unittest.TestCase):
    def setUp(self):
        self.m = Mentions(SOS, stop={"DIRECT", "MAIL", "MEDIA", "BUY", "POSTAGE", "PRODUCTION"})

    def who(self, desc, committee="Some PAC", side="D", paid=PAID):
        hit = self.m.find(committee, desc, paid, side)
        return hit and (hit[0], hit[2])

    def test_initials_and_last_name(self):
        self.assertEqual(self.who("Direct Mail JB Edwards"), ("JOHN BEL EDWARDS", "for"))

    def test_against(self):
        self.assertEqual(self.who("Direct Mail Postage - Anti Seabaugh", paid=date(2023, 9, 1)), ("ALAN SEABAUGH", "against"))

    def test_support_stays_on_the_committees_side(self):
        self.assertIsNone(self.who("TV - Eddie Rispone"))
        self.assertEqual(self.who("TV - Eddie Rispone", side="R"), ("EDDIE RISPONE", "for"))

    def test_a_different_first_name_is_not_a_match(self):
        self.assertIsNone(self.who("Direct Mail Postage - Kirk Talbot"))

    def test_chamber_committees_look_only_at_their_chamber(self):
        self.assertEqual(self.who("Media Buy Cormier", committee="House Democratic Campaign Committee of LA"),
                         ("MACK CORMIER", "for"))
        self.assertIsNone(self.who("Media Buy Cormier"))   # two Cormiers on the ballot

    def test_several_candidates_tie_nothing(self):
        self.assertIsNone(self.who("Radio Ad Buy Support Weston Broome Oppose Ted James", paid=date(2024, 10, 1), side=None))


if __name__ == "__main__":
    unittest.main()
