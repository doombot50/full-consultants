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
  4. Add FEC spending on Louisiana's U.S. House and Senate races (fec.py): what candidates' campaign committees paid
     those firms, and independent expenditures for or against Louisiana candidates. A federal-only payee counts as a
     firm when its name reads like one (classify.py) or when most of what it was paid was described as consulting,
     media, polling, mail or similar work.
  5. Check that every firm's engagements add back up to its payments.
"""
import gzip
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from classify import EXCLUDE, EXTRA, KEEP_UPPER, firm_name
from firms import FIRMS
from fec import CONSULTING_PURPOSE, load as load_fec, person_candidacies
from fetch import CACHE, FIRST_YEAR
from mixes import partners, role as firm_role
from pacs import BALLOT, Mentions, load_ballot, load_overrides, stopwords, title
from races import LEVELS, ORG, Matcher, label, level, merge_primaries, race_for, result, rounds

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


def fec_rows(F, matcher):
    """Board of Ethics-shaped rows for FEC spending: candidates' operating expenditures and independent expenditures.
    Extra keys: src='fec', fc (FEC committee id), cs (the candidate's federal candidacies), years (how far ahead a
    payment can count toward an election: six for the Senate), and for independent expenditures target/role/ds."""
    pc = person_candidacies(F, matcher)
    out = []
    for cmte, d, a, payee, purpose, image, entity in F["opex"]:
        cid = F["links"][cmte]
        key, cs = pc[cid]
        c = F["candidates"][cid]
        out.append(dict(contributor=payee, candidate=title(key), party=c["party"], amount=a, date=d, reportNumber=image,
                        description=purpose, src="fec", fc=cmte, entity=entity, cs=cs, years=6 if c["office"] == "S" else 3))
    for spender, name, cid, so, d, a, payee, purpose, image, etype in F["ie"]:
        key, cs = pc[cid]
        cp = F["candidates"][cid]["party"]
        cm = F["committees"].get(spender, {})
        p, ln = cm.get("party", "OTH"), cm.get("lean", "?")
        role = "for" if so == "S" else "against"
        # Democratic side: a Democratic committee or a group that backs Democrats; for a group with no clear side,
        # support for a Democrat or general-election spending against a Republican.
        if p in ("DEM", "REP"):
            ds = int(p == "DEM")
        elif ln in ("D", "R"):
            ds = int(ln == "D")
        else:
            ds = int((role == "for" and cp == "DEM") or (role == "against" and cp == "REP" and etype == "G"))
        person = bool(re.fullmatch(r"[A-Za-z'\- ]+, *[A-Za-z'\-\. ]+", payee.strip())) and not ORG.search(payee)
        out.append(dict(contributor=payee, candidate=" ".join(name.split()), party=p, amount=a, date=d, reportNumber=image,
                        description=purpose, src="fec", fc=spender, entity="IND" if person else "ORG", cs=cs,
                        years=6 if cid[0] == "S" else 3, target=key, role=role, ds=ds))
    return out


def fec_firms(rows):
    """Normalized payee -> firm for FEC payees: the name rule first, then (for organizations) whether most of what
    the payee was paid by Louisiana federal campaigns was for consulting-type work."""
    tot, work, org = defaultdict(float), defaultdict(float), defaultdict(bool)
    for r in rows:
        pk = norm(r["contributor"])
        tot[pk] += abs(amount(r))
        if re.search(CONSULTING_PURPOSE, (r["description"] or "").upper()):
            work[pk] += abs(amount(r))
        org[pk] |= r["entity"] != "IND"
    out = {}
    for pk in tot:
        f = firm_name(pk)
        if not f and pk and org[pk] and work[pk] > 0.5 * tot[pk] and not EXCLUDE.search(pk):
            f = " ".join(w if w in KEEP_UPPER else w.capitalize() for w in pk.split())
        out[pk] = f
    return out


def build():
    rows = load_rows()
    candidacies = merge_primaries(json.load(gzip.open(CACHE / "la_candidacies_raw.json.gz", "rt", encoding="utf-8")))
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
    F = load_fec()
    if F is None:
        print("no .cache/fec_la.json.gz; run scripts/fec.py to add federal races", file=sys.stderr)
    else:
        frows = fec_rows(F, matcher)
        ff = fec_firms(frows)
        pays += [(ff[norm(r["contributor"])], r) for r in frows if ff[norm(r["contributor"])]]

    def dem_side(r):
        if "ds" in r:
            return r["ds"]
        return r["party"] == "DEM" or (r["party"] not in ("DEM", "REP") and lean.get(r["candidate"]) != "R")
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
            cs = candidacies.get(own[0]["candidate"]) if own else matcher.match(r["candidate"], r["party"])
            # A state committee can't spend on a federal race: those come from the FEC.
            matched[k] = [c for c in cs or [] if level(c["office"]) != "federal"] or None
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
        if f in fid and "src" not in r and is_ballot(r["candidate"]) and not cands(r):
            by_date[r["candidate"]][mentions.next_election(date.fromisoformat(r["date"][:10]))] += amount(r)
    ballot_when = {n: max(ds, key=ds.get) for n, ds in by_date.items()}

    eng = {}           # (firm, race or kind, committee, target) -> engagement
    receipts = defaultdict(list)
    paid_by_firm = defaultdict(float)
    spelled = defaultdict(lambda: defaultdict(float))
    for f, r in pays:
        if f not in fid:
            continue
        a = amount(r)
        paid_by_firm[f] += a
        spelled[f][r["contributor"]] += abs(a)
        d = date.fromisoformat(r["date"][:10])
        party = r["party"] if r["party"] in ("DEM", "REP") else "OTH"
        ds = 1 if dem_side(r) else 0
        base = dict(f=fid[f], c=r["candidate"], p=party, ds=ds)

        # Which candidate's race this payment went toward, and how we know.
        target, role, via, c = None, "own", None, None
        if r.get("src") == "fec":
            cs = r["cs"]
            if r.get("target"):
                target, role, via = r["target"], r["role"], "fec"
            c = race_for(cs, d, r["years"])
            if c and int(c["date"][-4:]) < FIRST_YEAR:   # bills from the 2014 races paid in 2015
                c = None
            base["fc"] = r["fc"]
        elif cands(r):
            cs = cands(r)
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
            cs = None
            if target:
                cs = candidacies[target]
                c = race_for(cs, d)

        if c:
            year = int(c["date"][-4:])
            rid = race((c["office"], year), o=label(c["office"]), y=year, lv=level(c["office"]))
            rs = rounds(cs, c["office"], year)
            res, pct = result(rs)
            if all(x.get("placeholder") for x in rs):   # FEC filer the SoS never listed: no result to show
                res, pct = None, None
            ok = {"Won": 1, "Lost": 0}.get(res)
            if role == "against" and ok is not None:
                ok = 1 - ok
            ek = (fid[f], rid, r["candidate"], target, role, r.get("fc"))
            e = eng.get(ek) or eng.setdefault(ek, dict(base, r=rid, res=res, v=pct, ok=ok, a=0.0, n=0, y0=9999, y1=0))
            if target:
                e.update(t=title(target), role=role, via=via)
        elif "src" not in r and is_ballot(r["candidate"]):
            when = ballot_when.get(r["candidate"]) or mentions.next_election(d)
            name = ballot.get(r["candidate"], r["candidate"])
            rid = race(("ballot", name, when), o=name, y=when.year if when else d.year, lv="ballot")
            ek = (fid[f], rid, r["candidate"], None, "ballot")
            e = eng.get(ek) or eng.setdefault(ek, dict(base, r=rid, res=None, v=None, ok=None, a=0.0, n=0, y0=9999, y1=0))
        else:
            # pac: PAC, party or other group; u: candidate committee not matched to a ballot name; n: no election ahead
            kind = "pac" if r.get("target") else "n" if cs and not target else ("pac" if ORG.search(r["candidate"]) else "u")
            ek = (fid[f], kind, r["candidate"], r.get("fc"))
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
    often = partners(out_eng)
    by_firm = defaultdict(list)
    for i, e in enumerate(out_eng):
        by_firm[e["f"]].append(i)
    out_firms, used = [], set()
    for f in firms:
        es = [out_eng[i] for i in by_firm[fid[f]]]
        n = display_name(f, spelled[f])
        n = n if n.lower() not in used else f
        used.add(n.lower())
        x = dict(n=n, a=round(sum(e["a"] for e in es)), ad=round(sum(e["a"] for e in es if e["ds"])),
                 nr=len({e["r"] for e in es if e["r"] is not None}))
        ro = firm_role([(rc[4], rc[1]) for i in by_firm[fid[f]] for rc in out_rc[i]])
        if ro:
            x["ro"] = ro
        if often.get(fid[f]):
            x["w"] = often[fid[f]]   # [[partner firm, Democratic campaigns together, of those won]]
        out_firms.append(x)
    return dict(built=date.today().isoformat(), levels=[[k, n] for k, n, _ in LEVELS], firms=out_firms, races=races, eng=out_eng), out_rc


NAMED = set(FIRMS) | set(EXTRA.values())


def display_name(firm, spellings):
    """The name to show. Firms named in firms.py keep that name. Others are named after how they were paid most
    often, since the matching key drops digits and words like GROUP ("B3 CONSULTING" -> "B Consulting",
    "THE JUNE GROUP" -> "June"): business suffixes and punctuation come off and all-caps names get title case."""
    if firm in NAMED or not spellings:
        return firm
    raw = max(spellings, key=spellings.get)
    s = re.sub(r"[,\.]+", " ", raw)
    s = re.sub(r"\b(LLC|L L C|INC|CORP|CO|LTD|LP|LLP|PLLC)\b\.?", " ", s, flags=re.I)
    s = " ".join(re.sub(r"[^A-Za-z0-9&'/\- ]", " ", s).split())
    if not s or norm(s) != norm(firm.upper()) and not norm(s).startswith(norm(firm.upper())[:4]):
        return firm
    if s == s.upper():
        s = " ".join(w if w in KEEP_UPPER or any(ch.isdigit() for ch in w) else w.capitalize() for w in s.split())
    return s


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
