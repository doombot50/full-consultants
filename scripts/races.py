"""Match a Board of Ethics committee to its candidate's Secretary of State candidacies, and a payment to a race.

A committee's filer name ("William (Billy) Nungesser", "Landry, Jeff", "Kyle Green, Jr.") is matched to the
SoS ballot names in la_candidacies_raw.json.gz, and the candidacies of every name that fits are combined (the SoS
lists one person under several spellings, e.g. "J P MORRELL" and "JEAN PAUL JP MORRELL"). Names tried: the name as
filed, the nickname in parentheses or quotes in place of the first name ("BILLY NUNGESSER"), and each middle name
in place of the first ("COLLIN SIMS"), the initials ("J P MORRELL") and common short forms of the first name
("ED LARVADAIN"). Each also takes SoS names with the same first and last name whose middle
initials fit; with no middle name to check, only when there is a single such candidate.
"Last, First" filer names are flipped first. Committees that read like a PAC, party or fund are not matched,
and a loose match (not an exact name) whose candidacies are all from the other major party is rejected. Exact
names are kept across parties, since Louisiana candidates switch (Collin Sims filed as a Democrat, ran for DA as a
Republican).

A payment belongs to the committee's next real election (party-committee seats like DPEC/DSCC are skipped) held on
or after the payment date minus GRACE_DAYS (bills paid after election day, runoffs), and at most MAX_YEARS_AHEAD
later. Primary, general and runoff collapse into one race: office + election year.
"""
import re
from datetime import date, datetime, timedelta

GRACE_DAYS = 45
MAX_YEARS_AHEAD = 3

ORG = re.compile(
    r"\b(PAC|FUND|COMMITTEE|PARTY|ASSOCIATION|ASSN|FRIENDS|CITIZENS|COALITION|ALLIANCE|INC|LLC|CORP|POLITICAL|ACTION|"
    r"LEAGUE|FEDERATION|CAUCUS|FOUNDATION|SOCIETY|COUNCIL|BOARD|GROUP|ORGANIZATION|COMPANY|DEMOCRATS|REPUBLICANS|"
    r"PROJECT|FORWARD|INSTITUTE|WINS|VOTERS|EMPLOYEES|LOCAL|UNION|MAJORITY|LEADERSHIP|PEOPLE|AMERICA|LOUISIANA|ORLEANS|"
    r"TO ELECT|FOR)\b", re.I)


# First names that are the same name on a ballot ("Ed Larvadain" files as "Edward Larvadain").
SAME_FIRST = [{"ED", "EDWARD", "EDDIE"}, {"BILL", "BILLY", "WILLIAM", "WILL"}, {"BOB", "BOBBY", "ROBERT", "ROB", "ROBBY"},
              {"JIM", "JIMMY", "JAMES"}, {"JOE", "JOSEPH"}, {"MIKE", "MICHAEL"}, {"TOM", "TOMMY", "THOMAS"},
              {"PAT", "PATRICK", "PATRICIA"}, {"KEN", "KENNY", "KENNETH", "KENDRICKS"}, {"RON", "RONALD", "RONNIE"},
              {"DAN", "DANNY", "DANIEL"}, {"CHRIS", "CHRISTOPHER"}, {"STEVE", "STEVEN", "STEPHEN"},
              {"RICK", "RICKY", "RICHARD"}, {"DON", "DONALD"}, {"GREG", "GREGORY"}, {"LARRY", "LAWRENCE"},
              {"SANDY", "SANDRA"}, {"CHARLES", "CHARLIE", "CHUCK"}, {"KATHERINE", "KATHY", "KATIE"}, {"ELIZABETH", "BETH", "LIZ"},
              {"JENNIFER", "JENNY"}, {"ALEX", "ALEXANDER"}, {"TONY", "ANTHONY"}, {"NICK", "NICHOLAS"}, {"MATT", "MATTHEW"},
              {"ANDY", "ANDREW"}, {"BEN", "BENJAMIN"}, {"SAM", "SAMUEL"}, {"TIM", "TIMOTHY"}, {"DAVE", "DAVID"},
              {"DOUG", "DOUGLAS"}, {"JERRY", "GERALD"}, {"RAY", "RAYMOND"}, {"JEFF", "JEFFREY"}, {"KIM", "KIMBERLY"},
              {"CINDY", "CYNTHIA"}, {"DEBBIE", "DEBORAH"}, {"SUE", "SUSAN"}]
ALSO = {n: g - {n} for g in SAME_FIRST for n in g}


def N(s):
    s = re.sub(r"\b(DR|MR|MRS|MS|JR|SR|II|III|IV|ESQ|PHD|MD)\b\.?", " ", (s or "").upper())
    s = re.sub(r"[^A-Z ]", " ", s)
    return " ".join(s.split())


def parse_date(s):
    return datetime.strptime(s, "%m/%d/%Y").date()


class Matcher:
    def __init__(self, candidacies):
        self.C = candidacies
        self.by_firstlast = {}
        for k in candidacies:
            t = k.split()
            if len(t) >= 2:
                self.by_firstlast.setdefault((t[0], t[-1]), []).append(k)

    def names(self, filer):
        """(normalized name, trusted) pairs to try. Trusted: the name as filed, the nickname in place of the first name,
        and each middle name in place of the first name ("Julious Collin Sims" ran as "Collin Sims")."""
        raw = filer.strip()
        if "," in raw:
            last, first = raw.split(",", 1)
            if not re.fullmatch(r"\s*(JR|SR|II|III|IV)\.?\s*", first, re.I):   # "Kyle Green, Jr." is not "Last, First"
                raw = first + " " + last
        nick = re.search(r"[\(\"\u201c]([A-Za-z\.]+)[\)\"\u201d]", raw)
        plain = N(re.sub(r"\(.*?\)|\".*?\"|\u201c.*?\u201d", " ", raw))
        out = [plain]
        t = plain.split()
        if len(t) < 2:
            return [(plain, True)]
        if nick:
            out += [N(nick.group(1)) + " " + t[-1], " ".join(t[:-1] + [N(nick.group(1)), t[-1]])]
        for m in t[1:-1]:
            if len(m) > 1:
                out.append(m + " " + t[-1])
        loose = []
        if len(t) >= 3:   # "Jean Paul Morrell" also files as "J P Morrell"
            loose.append(" ".join(w[0] for w in t[:-1]) + " " + t[-1])
        for f in list(out):   # short and long forms of each first name tried ("Sandra" ran as "Sandy")
            w = f.split()
            loose += [a + " " + " ".join(w[1:]) for a in sorted(ALSO.get(w[0], ()))]
        return [(f, True) for f in out] + [(f, False) for f in loose]

    def keys(self, form, trusted=True):
        """SoS names that are the same person as `form`: the exact name, plus names with the same first and last
        name whose middle names fit, each with whether it is an exact match. A form with no middle name only takes others when there is one candidate."""
        t = form.split()
        if len(t) < 2:
            return []
        out = [(form, trusted)] if form in self.C else []
        same = [k for k in self.by_firstlast.get((t[0], t[-1]), []) if k != form]
        mid = t[1:-1]

        def middles(k):
            # The SoS often lists a nickname as a middle name ("JOSEPH JOE GIARRUSSO", "JEAN PAUL JP MORRELL");
            # a middle word that starts like the first name is taken as one and not checked.
            return [b for b in k.split()[1:-1] if not (len(b) > 1 and b[0] == t[0][0])]
        if not mid:
            plain = [k for k in same if not middles(k)]
            if not out and len(same) == 1:
                out.append((same[0], False))
            elif not out and len(plain) == 1:
                out.append((plain[0], False))
            elif out:
                # "JARED BROSSETT" and "JARED C BROSSETT" ran for the same seat: one person, two spellings.
                offices = {c["office"] for c in self.C[form] if not c["party_office"]}
                out += [(k, False) for k in same if offices & {c["office"] for c in self.C[k] if not c["party_office"]}]
            return out
        for k in same:
            km = middles(k)
            if not km or all(any(a[0] == b[0] for b in km) for a in mid):
                out.append((k, False))
        return out

    def match(self, filer, party=None):
        """Every SoS candidacy of the person behind a committee name, or None."""
        hits = [c for _, cs in self.match_keys(filer, party) for c in cs]
        if not hits:
            return None
        uniq = {(c["office"], c["date"]): c for c in hits}
        return list(uniq.values())

    def match_keys(self, filer, party=None):
        """[(SoS name, its candidacies)] for every ballot name that is the person behind a committee name."""
        if not filer or ORG.search(filer):
            return []
        seen, hits = set(), []
        for form, trusted in self.names(filer):
            for k, exact in self.keys(form, trusted):
                if k in seen:
                    continue
                seen.add(k)
                cs = self.C[k]
                if not exact and party in ("DEM", "REP"):   # a looser match must not cross party lines
                    parties = {c["party"] for c in cs if not c["party_office"]}
                    if parties and party not in parties and parties <= {"DEM", "REP"}:
                        continue
                hits.append((k, cs))
        return hits


def race_for(candidacies, paid, years_ahead=MAX_YEARS_AHEAD):
    """The candidacy a payment made on `paid` (a date) went toward, or None."""
    best = None
    for c in candidacies:
        if c["party_office"]:
            continue
        d = parse_date(c["date"])
        if d >= paid - timedelta(days=GRACE_DAYS) and (d - paid).days <= 365 * years_ahead:
            if best is None or d < parse_date(best["date"]):
                best = c
    return best


def rounds(candidacies, office, year):
    """Every round this candidate ran in for one race, in date order."""
    return sorted((c for c in candidacies if c["office"] == office and c["date"].endswith(str(year)) and not c["party_office"]),
                  key=lambda c: parse_date(c["date"]))


def result(rs, today=None):
    """Won / Lost / Runoff / Upcoming / Pending, and the vote share in the last round held."""
    today = today or date.today()
    last = rs[-1]
    if any(c["outcome"] == "Elected" for c in rs):
        res = "Won"
    elif last["outcome"] == "Defeated":
        res = "Lost"
    elif parse_date(last["date"]) > today:
        res = "Upcoming"
    elif last["outcome"] == "Runoff":
        res = "Runoff"
    else:
        res = last["outcome"] or "Pending"   # held, but no result posted yet
    held = [c for c in rs if c.get("vote_pct") is not None and parse_date(c["date"]) <= today]
    return res, (held[-1]["vote_pct"] if held else None)


# Race levels, checked in order.
MAJOR = r"New Orleans|Orleans Parish|(?<!West )Baton Rouge|Shreveport|Caddo Parish|Lafayette|Lake Charles|Calcasieu Parish|Kenner|Jefferson Parish|(?<!West )Monroe|Alexandria|Bossier City"
LEVELS = [
    ("federal", "Federal", r"^U\. ?S\."),
    ("statewide", "Statewide", r"^(Governor|Lieutenant Governor|Attorney General|Secretary of State|Treasurer|Commissioner of)\b|BESE|^PSC\b|Public Service Commission"),
    ("legislative", "Legislative", r"^State (Representative|Senator)\b"),
    ("judicial", "Judicial and DA", r"Judge|Associate Justice|Chief Justice|Magistrate|District Attorney"),
    ("city", "Major city and parish", MAJOR),
    ("ballot", "Ballot measures", r"(?!)"),   # set by pacs.py, never from an office name
    ("local", "Other local", r"."),
]


def level(office):
    for key, _, pat in LEVELS:
        if re.search(pat, office):
            return key
    return "local"


def label(office):
    """Readable office name: 'Mayor -- City of New Orleans' -> 'Mayor, City of New Orleans'."""
    s = re.sub(r"\s+", " ", office).strip()
    s = s.replace(" -- ", ", ").replace("--", ", ")
    return re.sub(r"\s+,", ",", s)


PRIMARY = re.compile(r"\s*-+\s*(Democratic|Republican|Libertarian|Green|Independent)\s+Party\s*$")


def merge_primaries(candidacies):
    """Closed party primaries (Congress, BESE, PSC and Supreme Court from 2026; Congress in 2008-10) are listed as
    their own office ("U. S. Senator -- Democratic Party"). Fold them into the office itself so the primary, its
    runoff and the general election are one race. Presidential nominee contests stay as they are."""
    for cs in candidacies.values():
        for c in cs:
            if not c["party_office"] and not c["office"].startswith("Presidential"):
                c["office"] = PRIMARY.sub("", c["office"])
    return candidacies
