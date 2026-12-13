"""Build data.js and receipts.js: every race that consultants Louisiana Democrats hire were paid on.

Usage:
    python scripts/fetch.py      # download inputs into .cache/
    python scripts/build.py      # write data.js and receipts.js

Steps:
  1. Read every Board of Ethics expenditure from 2016 on (all parties) and give each payee a firm name (classify.py).
  2. Keep the firms Louisiana Democrats use: any firm paid by a DEM committee or by a no-party PAC that doesn't
     lean Republican. Every payment to those firms is kept, whoever made it, so Republican clients show too.
  3. Match each candidate committee to its SoS candidacies and each payment to a race (races.py).
     Payments that can't be tied to a race stay in, listed under the committee that made them.
  4. Check that every firm's engagements add back up to its payments.
"""
import gzip
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from classify import firm_name
from fetch import CACHE, FIRST_YEAR
from pacs import BALLOT, Mentions, load_ballot, load_overrides, stopwords, title
from races import LEVELS, ORG, Matcher, label, level, race_for, result, rounds

ROOT = Path(__file__).resolve().parent.parent


# Name normalizers shared with the seating-chart export, so firm names match it.
def N(s):
    s = re.sub(r"[^A-Z ]", " ", (s or "").upper())
    s = re.sub(r"\b(JR|SR|II|III|IV)\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"\b(LLC|INC|L L C|CORP|CO|LTD|THE|GROUP)\b", "", N(s))).strip()


def key(s):
    w = [x for x in N(s).split(" ") if len(x) > 1]
    return w[0] + " " + w[-1] if w else ""


def amount(r):
    try:
        return float(r["amount"])
    except (TypeError, ValueError, KeyError):
        return 0.0


def load_rows():
    rows = []
    for y in range(FIRST_YEAR, date.today().year + 1):
        p = CACHE / f"expenditures_yr{y}.json.gz"
        if not p.exists():
            continue
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            rows += [json.loads(line) for line in fh if line.strip()]
    if not rows:
        sys.exit("no expenditure files in .cache/; run scripts/fetch.py first")
    return rows


def pac_lean(rows):
    """Lean of each no-party committee, the same rule as the seating chart's export:
    Republican when its name says so, or when over 65% of its traceable spending went to GOP candidates or to
    vendors paid over 80% by GOP candidates; '?' under $5K traceable."""
    cp = {}
    for r in rows:
        if r["party"] in ("DEM", "REP"):
            k = key(r["candidate"])
            if k:
                cp[k] = r["party"] if cp.get(k, r["party"]) == r["party"] else "MIX"
    V = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        if r["party"] == "DEM":
            V[N(r["contributor"])][0] += amount(r)
        elif r["party"] == "REP":
            V[N(r["contributor"])][1] += amount(r)
    C = {}
    for r in rows:
        if r["party"] in ("DEM", "REP"):
            continue
        c = C.setdefault(r["candidate"], [0.0, 0.0])   # [toward D, toward R]
        a, p = amount(r), cp.get(key(r["contributor"]))
        if p == "DEM":
            c[0] += a
        elif p == "REP":
            c[1] += a
        else:
            v = V.get(N(r["contributor"]))
            if v and v[0] + v[1] > 50000:
                if v[1] / (v[0] + v[1]) > 0.8:
                    c[1] += a
                elif v[0] / (v[0] + v[1]) > 0.8:
                    c[0] += a
    gop = re.compile(r"REPUBLICAN|\bGOP\b|CONSERVATIVE|TRUMP|MAGA|\bLABI\b|LANDRY|CASSIDY|SCALISE|PATRIOT", re.I)
    lean = {}
    for n, (sd, sr) in C.items():
        lean[n] = "R" if gop.search(n) else ("?" if sr + sd < 5000 else ("R" if sr / (sr + sd) > 0.65 else ("D" if sd / (sr + sd) > 0.65 else "mix")))
    return lean


def build():
    rows = load_rows()
    candidacies = json.load(gzip.open(CACHE / "la_candidacies_raw.json.gz", "rt", encoding="utf-8"))
    matcher = Matcher(candidacies)
    lean = pac_lean(rows)

    firm_of = {}
    pays = []
    for r in rows:
        pk = norm(r["contributor"])
        if pk not in firm_of:
            firm_of[pk] = firm_name(pk)
        if firm_of[pk]:
            pays.append((firm_of[pk], r))

    dem_side = lambda r: r["party"] == "DEM" or (r["party"] not in ("DEM", "REP") and lean.get(r["candidate"]) != "R")
    firms = sorted({f for f, r in pays if dem_side(r)})
    fid = {f: i for i, f in enumerate(firms)}

    overrides = load_overrides()
    ballot = load_ballot()
    mentions = Mentions(candidacies, stopwords(rows))

    # Committee -> candidacies, cached by (name, party). A `self` override names the SoS ballot name.
    matched = {}

    def cands(r):
        k = (r["candidate"], r["party"])
        if k not in matched:
            own = [o for o in overrides.get(r["candidate"], []) if o["role"] == "self"]
            matched[k] = candidacies.get(own[0]["candidate"]) if own else matcher.match(r["candidate"], r["party"])
        return matched[k]

    def side(r):
        if r["party"] in ("DEM", "REP"):
            return r["party"][0]
        return {"D": "D", "R": "R"}.get(lean.get(r["candidate"]))

    races, race_id = [], {}

    def race(key, **kw):
        if key not in race_id:
            race_id[key] = len(races)
            races.append(kw)
        return race_id[key]

    # A ballot committee's spending all goes to the election its money went toward most
    # (early consulting can fall before an earlier election date).
    is_ballot = lambda name: name in ballot or bool(BALLOT.search(name))
    by_date = defaultdict(lambda: defaultdict(float))
    for f, r in pays:
        if f in fid and is_ballot(r["candidate"]) and not cands(r):
            by_date[r["candidate"]][mentions.next_election(date.fromisoformat(r["date"][:10]))] += amount(r)
    ballot_when = {n: max(ds, key=ds.get) for n, ds in by_date.items()}

    eng = {}           # (firm, race or kind, committee, target) -> engagement
    receipts = defaultdict(list)
    paid_by_firm = defaultdict(float)
    for f, r in pays:
        if f not in fid:
            continue
        a = amount(r)
        paid_by_firm[f] += a
        d = date.fromisoformat(r["date"][:10])
        party = r["party"] if r["party"] in ("DEM", "REP") else "OTH"
        ds = 1 if dem_side(r) else 0
        base = dict(f=fid[f], c=r["candidate"], p=party, ds=ds)

        # Which candidate's race this payment went toward, and how we know.
        target, role, via, c = None, "own", None, None
        cs = cands(r)
        if cs:
            c = race_for(cs, d)
        else:
            link = next((o for o in overrides.get(r["candidate"], []) if o["role"] != "self" and o["frm"] <= d <= o["to"]), None)
            if link:
                target, role, via = link["candidate"], link["role"], "list"
            elif ORG.search(r["candidate"]) and not is_ballot(r["candidate"]):
                hit = mentions.find(r["candidate"], r.get("description"), d, side(r))
                if hit:
                    target, _, role = hit
                    via = "desc"
            if target:
                cs = candidacies[target]
                c = race_for(cs, d)

        if c:
            year = int(c["date"][-4:])
            rid = race((c["office"], year), o=label(c["office"]), y=year, lv=level(c["office"]))
            res, pct = result(rounds(cs, c["office"], year))
            ok = {"Won": 1, "Lost": 0}.get(res)
            if role == "against" and ok is not None:
                ok = 1 - ok
            ek = (fid[f], rid, r["candidate"], target, role)
            e = eng.get(ek) or eng.setdefault(ek, dict(base, r=rid, res=res, v=pct, ok=ok, a=0.0, n=0, y0=9999, y1=0))
            if target:
                e.update(t=title(target), role=role, via=via)
        elif is_ballot(r["candidate"]):
            when = ballot_when.get(r["candidate"]) or mentions.next_election(d)
            name = ballot.get(r["candidate"], r["candidate"])
            rid = race(("ballot", name, when), o=name, y=when.year if when else d.year, lv="ballot")
            ek = (fid[f], rid, r["candidate"], None, "ballot")
            e = eng.get(ek) or eng.setdefault(ek, dict(base, r=rid, res=None, v=None, ok=None, a=0.0, n=0, y0=9999, y1=0))
        else:
            # pac: PAC, party or other group; u: candidate committee not matched to a ballot name; n: no election ahead
            kind = "n" if cs else ("pac" if ORG.search(r["candidate"]) else "u")
            ek = (fid[f], kind, r["candidate"])
            e = eng.get(ek) or eng.setdefault(ek, dict(base, r=None, k=kind, a=0.0, n=0, y0=9999, y1=0))
        e["a"] += a
        e["n"] += 1
        e["y0"], e["y1"] = min(e["y0"], d.year), max(e["y1"], d.year)
        receipts[ek].append([r["date"][:10], round(a, 2), r.get("reportNumber") or "", r["contributor"], r.get("description") or ""])

    # Check: every firm's engagements add up to its payments.
    tot = defaultdict(float)
    for e in eng.values():
        tot[e["f"]] += e["a"]
    for f, i in fid.items():
        assert abs(tot[i] - paid_by_firm[f]) < 0.01, f"{f}: engagements {tot[i]:.2f} != payments {paid_by_firm[f]:.2f}"

    # Firms: totals, Democratic-side share, race count.
    out_eng, out_rc = [], []
    for ek, e in sorted(eng.items(), key=lambda kv: (-kv[1]["a"])):
        e["a"] = round(e["a"], 2)
        out_eng.append(e)
        out_rc.append(sorted(receipts[ek]))
    F = []
    for f in firms:
        es = [e for e in out_eng if e["f"] == fid[f]]
        F.append(dict(n=f, a=round(sum(e["a"] for e in es)), ad=round(sum(e["a"] for e in es if e["ds"])),
                      nr=len({e["r"] for e in es if e["r"] is not None})))
    return dict(built=date.today().isoformat(), levels=[[k, n] for k, n, _ in LEVELS], firms=F, races=races, eng=out_eng), out_rc


def write_js(path, name, obj):
    Path(path).write_text(f"window.{name}=" + json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    data, rc = build()
    write_js(ROOT / "data.js", "D", data)
    write_js(ROOT / "receipts.js", "R", rc)
    e = data["eng"]
    tied = sum(x["a"] for x in e if x["r"] is not None)
    print(f"wrote data.js: {len(data['firms'])} firms, {len(data['races'])} races, {len(e)} engagements; "
          f"{tied / sum(x['a'] for x in e):.0%} of dollars tied to a race")
