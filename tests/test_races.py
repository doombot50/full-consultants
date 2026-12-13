"""Matcher and race-assignment cases. Run: python -m unittest discover tests"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from races import Matcher, level, race_for, result


def c(office, d, outcome="Elected", party="DEM", pct=55.0, party_office=False):
    return dict(office=office, date=d, outcome=outcome, party=party, vote_pct=pct, party_office=party_office)


SOS = {
    "BILLY NUNGESSER": [c("Lieutenant Governor", "10/24/2015", party="REP")],
    "WILLIAM BILLY NUNGESSER": [c("Lieutenant Governor", "10/12/2019", party="REP")],
    "J P MORRELL": [c("Orleans Parish Councilmember at Large -- Division 2", "10/11/2025")],
    "JEAN PAUL JP MORRELL": [c("Orleans Parish Councilmember at Large -- Division 2", "11/13/2021")],
    "COLLIN SIMS": [c("District Attorney -- 22nd Judicial District Court", "03/23/2024", party="REP")],
    "ED LARVADAIN": [c("State Representative -- 26th Representative District", "10/12/2019")],
    "JAMES SIMS": [c("Mayor -- Town of Farmerville", "10/02/2015")],
    "JAMES T SIMS": [c("Mayor -- Town of Oil City", "11/05/2024")],
    "PAT SMITH": [c("Mayor -- City of Kenner", "03/23/2024", party="REP")],
    "JARED BROSSETT": [c("Orleans Parish Councilmember -- District D", "10/14/2017")],
    "JARED C BROSSETT": [c("Orleans Parish Councilmember -- District D", "11/13/2021")],
    "SHAWN WILSON": [c("Avoyelles Parish Police Juror -- District 4", "03/29/2025")],
    "SHAWN D WILSON": [c("Governor", "10/14/2023", "Defeated")],
}


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.m = Matcher(SOS)

    def years(self, name, party="DEM"):
        return sorted(x["date"][-4:] for x in self.m.match(name, party) or [])

    def test_nickname_spellings_combine(self):
        self.assertEqual(self.years("William (Billy) Nungesser", "REP"), ["2015", "2019"])

    def test_initials_and_full_name_combine(self):
        self.assertEqual(self.years("Jean Paul Morrell"), ["2021", "2025"])

    def test_middle_name_exact_match_crosses_party(self):
        self.assertEqual(self.years("Julious Collin Sims"), ["2024"])

    def test_last_first_and_short_first_name(self):
        self.assertEqual(self.years("Larvadain, III Edward"), ["2019"])

    def test_no_middle_name_takes_only_exact_when_ambiguous(self):
        self.assertEqual(self.years("James Sims"), ["2015"])

    def test_same_seat_spellings_combine(self):
        self.assertEqual(self.years("Jared Brossett"), ["2017", "2021"])

    def test_namesake_for_a_different_office_is_not_combined(self):
        self.assertEqual(self.years("Shawn Wilson"), ["2025"])   # fixed by overrides/committees.csv

    def test_loose_match_does_not_cross_party(self):
        self.assertIsNone(self.m.match("Patrick Smith", "DEM"))

    def test_committees_are_not_matched(self):
        self.assertIsNone(self.m.match("Friends of Collin Sims", "DEM"))


class RaceTest(unittest.TestCase):
    def test_next_election_with_grace(self):
        cs = [c("State Senator -- 5th Senatorial District", "11/08/2022"), c("Mayor -- City of New Orleans", "10/11/2025")]
        self.assertEqual(race_for(cs, date(2022, 12, 1))["date"], "11/08/2022")   # bill paid after election day
        self.assertEqual(race_for(cs, date(2023, 3, 1))["date"], "10/11/2025")
        self.assertIsNone(race_for(cs, date(2026, 1, 1)))

    def test_party_seats_skipped(self):
        cs = [c("DPEC Member(s) -- District B", "03/23/2024", party_office=True)]
        self.assertIsNone(race_for(cs, date(2024, 1, 1)))

    def test_result(self):
        rs = [c("Mayor", "10/14/2017", "Runoff", pct=39.0), c("Mayor", "11/18/2017", "Elected", pct=60.4)]
        self.assertEqual(result(rs, date(2018, 1, 1)), ("Won", 60.4))
        self.assertEqual(result([c("Mayor", "10/14/2017", "Defeated", pct=12.0)], date(2018, 1, 1)), ("Lost", 12.0))

    def test_levels(self):
        self.assertEqual(level("Mayor -- City of New Orleans"), "city")
        self.assertEqual(level("Mayor -- City of West Monroe"), "local")
        self.assertEqual(level("Judge -- Civil District Court, Division N"), "judicial")
        self.assertEqual(level("Orleans Parish Justice of the Peace -- 1st Justice Court"), "city")
        self.assertEqual(level("Attorney General"), "statewide")
        self.assertEqual(level("State Representative --  97th Representative District"), "legislative")


if __name__ == "__main__":
    unittest.main()
