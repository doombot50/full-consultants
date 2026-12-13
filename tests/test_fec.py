"""FEC joining cases. Run: python -m unittest discover tests"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from build import display_name, fec_firms
from fec import fec_date, general_day, lean, matcher_display, office_name, person_candidacies
from races import Matcher, merge_primaries, race_for


def c(office, d, outcome="Elected", party="DEM"):
    return dict(office=office, date=d, outcome=outcome, party=party, vote_pct=50.0, rank=2, party_office=False)


class Fec(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(fec_date("07/20/2023"), "2023-07-20")
        self.assertEqual(fec_date("27-SEP-24"), "2024-09-27")
        self.assertIsNone(fec_date(""))
        self.assertEqual(general_day(2026), date(2026, 11, 3))
        self.assertEqual(general_day(2024), date(2024, 11, 5))
        self.assertEqual(office_name("H", "02"), "U. S. Representative -- 2nd Congressional District")
        self.assertEqual(office_name("S", "00"), "U. S. Senator")

    def test_names(self):
        self.assertEqual(matcher_display("FIELDS, CLEO"), "CLEO FIELDS")
        self.assertEqual(matcher_display("BAUCUM, RALPH W DR III"), "RALPH W BAUCUM")
        self.assertEqual(matcher_display("ELLISON, GREGORY W LT COL"), "GREGORY W ELLISON")

    def test_lean(self):
        self.assertEqual(lean({"DEM": 900, "REP": 100}, set()), "D")
        self.assertEqual(lean({"REP": 1000}, {"REP"}), "R")           # GOP group attacking a Republican in a primary
        self.assertEqual(lean({}, {"DEM"}), "R")
        self.assertEqual(lean({}, {"REP"}), "?")
        self.assertEqual(lean({"DEM": 500, "REP": 500}, set()), "mix")

    def test_closed_primaries_are_one_race(self):
        sos = merge_primaries({
            "JAMIE DAVIS": [c("U. S. Senator -- Democratic Party", "05/16/2026", "Runoff"),
                            c("U. S. Senator -- Democratic Party", "06/27/2026", "Advances"),
                            c("U. S. Senator", "11/03/2026", "Defeated")],
            "X Y": [c("U. S. Representative -- 2nd Congressional District-Democratic Party", "09/06/2008", "Defeated"),
                    c("Presidential Nominee -- Democratic Party", "03/05/2024")],
        })
        self.assertEqual({x["office"] for x in sos["JAMIE DAVIS"]}, {"U. S. Senator"})
        self.assertEqual(sos["X Y"][0]["office"], "U. S. Representative -- 2nd Congressional District")
        self.assertEqual(sos["X Y"][1]["office"], "Presidential Nominee -- Democratic Party")

    def test_person_candidacies(self):
        sos = {
            "CLEO FIELDS": [c("U. S. Representative -- 6th Congressional District", "11/05/2024"),
                            c("State Senator -- 14th Senatorial District", "10/12/2019")],
            "MIKE JOHNSON": [c("U. S. Representative -- 4th Congressional District", "11/08/2016", party="REP")],
        }
        F = {"candidates": {
            "H4LA06211": dict(name="FIELDS, CLEO", party="DEM", office="H", runs=[[2024, "06", "C"]]),
            # Elected unopposed in 2018, so never on the SoS results; 2020 run filed but not a candidate.
            "H6LA04138": dict(name="JOHNSON, JAMES MICHAEL (MIKE)", party="REP", office="H",
                              runs=[[2016, "04", "C"], [2018, "04", "C"], [2020, "04", "N"]]),
        }}
        pc = person_candidacies(F, Matcher(sos), today=date(2026, 12, 1))
        key, cs = pc["H4LA06211"]
        self.assertEqual(key, "CLEO FIELDS")
        self.assertEqual([x["office"] for x in cs], ["U. S. Representative -- 6th Congressional District"])   # no state race
        key, cs = pc["H6LA04138"]
        self.assertEqual(key, "MIKE JOHNSON")
        self.assertEqual(sorted(x["date"] for x in cs), ["11/06/2018", "11/08/2016"])
        self.assertTrue(race_for(cs, date(2018, 6, 1))["placeholder"])

    def test_firms(self):
        rows = [dict(contributor="THE JUNE GROUP", description="CAMPAIGN CONSULTING", amount=1000, entity="ORG"),
                dict(contributor="SMITH, JANE", description="CONSULTING", amount=1000, entity="IND"),
                dict(contributor="AMERICAN EXPRESS", description="CREDIT CARD PAYMENT", amount=9000, entity="ORG"),
                dict(contributor="WINRED TECHNICAL SERVICES", description="DIGITAL CONSULTING", amount=10, entity="ORG")]
        ff = fec_firms(rows)
        self.assertEqual(ff["JUNE"], "June")
        self.assertIsNone(ff["SMITH JANE"])
        self.assertIsNone(ff["AMERICAN EXPRESS"])
        self.assertIsNone(ff["WINRED TECHNICAL SERVICES"])
        self.assertEqual(display_name("June", {"THE JUNE GROUP": 1000}), "The June Group")
        self.assertEqual(display_name("B Consulting", {"B3 CONSULTING LLC": 10}), "B3 Consulting")
        self.assertEqual(display_name("Ourso Beychok", {"OURSO BEYCHOK INC": 10}), "Ourso Beychok")


if __name__ == "__main__":
    unittest.main()
