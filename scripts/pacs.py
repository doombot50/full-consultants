"""Tie PAC, party and ballot-committee spending to races.

Three ways, tried in this order for a payment from a committee that isn't a candidate's own:

1. overrides/committees.csv: hand-kept links. `self` rows name a candidate committee's SoS ballot name when the
   matcher can't find it; `for` and `against` rows tie a PAC to the candidate it spent for or against, optionally
   only between two dates. The payment then goes to that candidate's next election, as for their own committee.
2. Ballot committees (a name about a proposition, amendment, tax or millage, or listed in overrides/ballot.csv):
   the payment goes to the next election date on the Secretary of State calendar.
3. The payment's description names a candidate ("Direct Mail JB Edwards", "Polling J. Luneau",
   "Direct Mail Postage - Anti Seabaugh"): the candidate must be on a ballot from 45 days before the payment to
   about a year after it, on the committee's side of the aisle unless the description says it is against them.
   A last name alone counts only when it isn't an everyday word in filings and only one such candidate fits;
   with a first name or initial beside it, the name is matched even if the last name is a common word. A different
   first name beside it ("Kirk Talbot" is not Chad Talbot), or a description that names more than one candidate
   (slate mailers, "Support Weston Broome Oppose Ted James"), ties nothing.
   Party caucus committees only look at their chamber's races.
"""
import csv
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from races import ALSO, N, parse_date, race_for

ROOT = Path(__file__).resolve().parent.parent
WINDOW_BEFORE = timedelta(days=45)
WINDOW_AFTER = timedelta(days=400)
AGAINST = re.compile(r"\b(ANTI|OPPOS\w*|AGAINST|CONTRAST|ATTACK|NEGATIVE)\b")
SUPPORT = re.compile(r"\b(SUPPORT\w*|BENEFI\w*|FAVOR)\b")
BALLOT = re.compile(r"BALLOT|PROPOSITION|PROPOSAL|AMENDMENT|\bYES\b|VOTE (YES|NO)|MILLAGE|\bTAX\b|RENEWAL|REFERENDUM|CHARTER CHANGE", re.I)
CHAMBER = [(re.compile(r"HOUSE DEMOCRATIC|HOUSE REPUBLICAN|\bHDCC\b", re.I), r"^State Representative"),
           (re.compile(r"SENATE DEMOCRATIC|SENATE REPUBLICAN|\bSDCC\b", re.I), r"^State Senator")]
STOP_COMMITTEES = 25
# Last names that are also place names in filings ("New York event", "Baton Rouge office").
PLACES = {"YORK", "ORLEANS", "ROUGE", "BATON", "LAFAYETTE", "MONROE", "ALEXANDRIA", "SHREVEPORT", "KENNER", "HOUMA",
          "SLIDELL", "WASHINGTON", "JACKSON", "JEFFERSON", "LOUISIANA", "TEXAS", "MISSISSIPPI", "DALLAS", "HOUSTON",
          "ATLANTA", "AUSTIN", "PARISH", "STATE", "CITY", "COUNTY"}   # a word used in descriptions by this many committees is an everyday word, not a name


def title(key):
    return " ".join(w if len(w) <= 2 and w not in ("JR", "SR") else w.capitalize() for w in key.split())


def load_overrides(path=ROOT / "overrides" / "committees.csv"):
    """committee -> list of dict(candidate, role, from, to)."""
    out = defaultdict(list)
    if path.exists():
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                out[r["committee"]].append(dict(candidate=r["candidate"], role=r["role"],
                                                frm=date.fromisoformat(r["from"]) if r["from"] else date.min,
                                                to=date.fromisoformat(r["to"]) if r["to"] else date.max))
    return out


def load_ballot(path=ROOT / "overrides" / "ballot.csv"):
    """committee -> measure label (blank label: use the committee name)."""
    out = {}
    if path.exists():
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                out[r["committee"]] = r["measure"] or r["committee"]
    return out


def stopwords(rows):
    """Words that many different committees use in descriptions: everyday filing vocabulary."""
    seen = defaultdict(set)
    for r in rows:
        d = r.get("description")
        if d:
            for w in set(N(d).split()):
                if len(seen[w]) < STOP_COMMITTEES:
                    seen[w].add(r["candidate"])
    return {w for w, s in seen.items() if len(s) >= STOP_COMMITTEES}


class Mentions:
    def __init__(self, candidacies, stop):
        self.C = candidacies
        self.stop = stop
        self.by_last = defaultdict(list)
        for k, cs in candidacies.items():
            t = k.split()
            if len(t) >= 2 and len(t[-1]) >= 3 and any(not c["party_office"] and c["date"][-4:] >= "2015" for c in cs):
                self.by_last[t[-1]].append(k)
        self.first_names = {w for k in candidacies for w in k.split()[:-1] if len(w) > 2}   # first and middle names
        dates = {parse_date(c["date"]) for cs in candidacies.values() for c in cs}
        self.election_dates = sorted(dates)

    def next_election(self, paid):
        for d in self.election_dates:
            if d >= paid - WINDOW_BEFORE:
                return d
        return None

    def find(self, committee, desc, paid, side):
        """(SoS name, candidacy, role) for a candidate the description names, or None.
        side: 'D' or 'R' for the committee's lean, or None."""
        if not desc:
            return None
        words = N(desc).split()
        ws = set(words)
        against, support = AGAINST.search(N(desc)), SUPPORT.search(N(desc))
        if against and support:   # "Support Weston Broome Oppose Ted James": can't tell which name is which
            return None
        role = "against" if against else "for"
        scope = next((pat for rx, pat in CHAMBER if rx.search(committee)), None)
        strong, weak, named_words = {}, {}, set()
        for i, w in enumerate(words):
            if len(w) < 3 or w not in self.by_last or w in PLACES:
                continue
            before = words[i - 1] if i else ""
            after = words[i + 1] if i + 1 < len(words) else ""
            for k in self.by_last[w]:
                c = race_for(self.C[k], paid)
                if not c or parse_date(c["date"]) - paid > WINDOW_AFTER:
                    continue
                if scope and not re.search(scope, c["office"]):
                    continue
                first = k.split()[:-1]
                named = bool(before) and (before in first or before in ALSO.get(first[0], ()) or
                                          (len(before) <= 2 and before[0] == first[0][0]))
                # "Kirk Talbot" is not Chad Talbot; "Reid Falconer" is not a candidate named Reid.
                if not named and len(before) > 2 and before in self.first_names and before not in self.stop:
                    continue
                if after in self.by_last and len(after) > 2 and after not in self.stop and \
                        any(x.split()[0] == w for x in self.by_last[after]):
                    continue
                named_words.add(w)
                if role == "for" and side and c["party"] in ("DEM", "REP") and c["party"] != {"D": "DEM", "R": "REP"}[side]:
                    continue
                (strong if named else weak)[k] = c
        if len(named_words) > 1:   # several candidates named: a slate mailer or a for-and-against piece
            return None
        def one(hits):
            # Several SoS spellings of one person point at the same race: count them once.
            races = {(c["office"], c["date"][-4:]): (k, c) for k, c in hits.items()}
            return next(iter(races.values())) if len(races) == 1 else None
        hit = one(strong) if strong else (one(weak) if weak else None)
        if not hit or (not strong and hit[0].split()[-1] in self.stop):
            return None
        return hit[0], hit[1], role
