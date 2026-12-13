"""Which firms Democratic campaigns hire together, and what each firm mostly does.

A team is the set of firms one Democratic-side candidate campaign paid at least TEAM_MIN for one race (its own
committee, not PACs or outside groups). Two firms are "often hired with" each other when they were on the same
team; each firm lists its PARTNERS most frequent partners. A firm's role is the kind of work most of its money
was described as, read from payment descriptions, so it is approximate.
"""
import itertools
import re
from collections import Counter, defaultdict

TEAM_MIN = 5000
PARTNERS = 5
ROLES = [   # checked in order; the first that matches a description wins
    ("poll", r"POLL|SURVEY|RESEARCH"),
    ("mail", r"MAIL|POSTCARD|PRINT|PUSH ?CARD|LITERATURE"),
    ("media", r"\bTV\b|TELEVISION|MEDIA BUY|RADIO|CABLE|AD(VERTISING)? BUY|PLACEMENT|BROADCAST|COMMERCIAL|VIDEO|PRODUCTION"),
    ("digital", r"DIGITAL|ONLINE|FACEBOOK|SOCIAL|WEB|TEXT|SMS|EMAIL"),
    ("field", r"CANVASS|FIELD|GOTV|PHONE|DOOR|WORKERS"),
    ("fundraising", r"FUNDRAIS|FINANCE CONSULT|COMPLIANCE"),
    ("general", r"CONSULT|STRATEG|MANAGEMENT|RETAINER|GENERAL"),
]


def role(descriptions):
    """descriptions: [(text, amount)] -> the role most of the described money went to, or None."""
    w = Counter()
    for text, a in descriptions:
        u = (text or "").upper()
        for k, pat in ROLES:
            if re.search(pat, u):
                w[k] += abs(a)
                break
    return w.most_common(1)[0][0] if w else None


def partners(eng):
    """eng: engagements as written to data.js (f, r, c, ds, role, a, ok) -> firm index -> [[partner, campaigns, won]]."""
    team = defaultdict(lambda: defaultdict(float))
    ok = {}
    for e in eng:
        if e["r"] is None or not e["ds"] or e.get("role", "own") != "own" or e.get("fc") and e.get("t"):
            continue
        k = (e["r"], e["c"])
        team[k][e["f"]] += e["a"]
        ok[k] = e.get("ok")
    pair, won = Counter(), Counter()
    for k, fs in team.items():
        members = sorted(f for f, a in fs.items() if a >= TEAM_MIN)
        for a, b in itertools.combinations(members, 2):
            pair[a, b] += 1
            won[a, b] += ok[k] == 1
    out = defaultdict(list)
    for (a, b), n in pair.items():
        out[a].append([b, n, won[a, b]])
        out[b].append([a, n, won[a, b]])
    return {f: sorted(ps, key=lambda p: (-p[1], -p[2], p[0]))[:PARTNERS] for f, ps in out.items()}
