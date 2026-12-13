"""FEC data for Louisiana's U.S. House and Senate races.

Downloads the FEC bulk files for each two-year cycle from 2016 on and keeps what Louisiana federal races need:
  - cn<yy>.zip   candidates: every House and Senate candidate running in Louisiana
  - ccl<yy>.zip  candidate-committee links: each candidate's principal and authorized committees
                 (joint fundraising committees are left out: they pay vendors for several candidates at once)
  - cm<yy>.zip   committees: names and party of the groups making independent expenditures
  - oppexp<yy>.zip  operating expenditures (Schedule B line 17) of those campaign committees
  - independent_expenditure_<yyyy>.csv  Schedule E spending for or against Louisiana candidates, by anyone

The result goes to .cache/fec_la.json.gz, which build.py reads. Raw downloads stay in .cache/fec/.

Amendments: the bulk files keep every version of a report. Operating expenditures keep only the latest filing of
each report (committee + report year + report type); independent expenditures drop filings that a later
amendment replaced, then keep one row per spender and transaction id.

Usage:
    python scripts/fec.py [--refresh]
"""
import argparse
import csv
import gzip
import io
import json
import os
import re
import sys
import urllib.request
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch import CACHE, FIRST_YEAR
from races import N

RAW = CACHE / "fec"
OUT = CACHE / "fec_la.json.gz"
# fec.gov serves bulk downloads from this bucket; the bucket is tried when fec.gov can't be reached.
SOURCES = ["https://www.fec.gov/files/bulk-downloads/",
           "https://cg-519a459a-0ea3-42c2-b7bc-fa1143481f74.s3-us-gov-west-1.amazonaws.com/bulk-downloads/"]
CONSULTING_PURPOSE = (r"CONSULT|STRATEG|MEDIA (BUY|PLACEMENT|PRODUCTION)|ADVERTIS|\bADS?\b|POLL|SURVEY|RESEARCH|DIRECT MAIL|"
                      r"MAIL(ER|ING)? (PROGRAM|PRODUCTION|DESIGN)|DIGITAL|PRODUCTION|FUNDRAISING (CONSULT|COUNSEL|SERV)|"
                      r"FIELD (SERV|CANVASS|PROGRAM)|CANVASS|COMMUNICATIONS|PUBLIC RELATIONS|VIDEO|TELEVISION|\bTV\b|RADIO")


def cycles(today=None):
    y = (today or date.today()).year
    return list(range(FIRST_YEAR, y + (2 if y % 2 else 1), 2))


def get(path, refresh):
    """Download bulk-downloads/<path> into .cache/fec/, trying fec.gov then its bucket."""
    dest = RAW / path.replace("/", "_")
    if dest.exists() and not refresh:
        return dest
    for base in SOURCES:
        try:
            print(f"downloading {path}", file=sys.stderr)
            urllib.request.urlretrieve(base + path, str(dest) + ".part")
            os.replace(str(dest) + ".part", dest)
            return dest
        except Exception as e:
            print(f"  {base}: {e}", file=sys.stderr)
    return None


def pipe_rows(zpath):
    with zipfile.ZipFile(zpath) as z:
        with z.open(z.namelist()[0]) as fh:
            yield from csv.reader(io.TextIOWrapper(fh, encoding="latin-1"), delimiter="|", quoting=csv.QUOTE_NONE)


def fec_date(s):
    """'07/20/2023', '20-JUL-23' or '2023-07-20' -> '2023-07-20', or None."""
    s = (s or "").strip()
    for fmt in ("%m/%d/%Y", "%d-%b-%y", "%Y-%m-%d", "%m%d%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def party(p):
    return {"DEM": "DEM", "REP": "REP"}.get((p or "").strip().upper()[:3], "OTH")


def extract(refresh=False):
    RAW.mkdir(parents=True, exist_ok=True)
    cands, links, cmtes = {}, {}, {}
    files = {}
    for cy in cycles():
        yy = f"{cy % 100:02d}"
        files[cy] = {k: get(f"{cy}/{k}{yy}.zip", refresh) for k in ("cn", "ccl", "cm", "oppexp")}
        files[cy]["ie"] = get(f"{cy}/independent_expenditure_{cy}.csv", refresh)

    # Candidates running for the House or Senate in Louisiana, with every district and election year they filed for.
    for cy, f in files.items():
        if not f["cn"]:
            continue
        for r in pipe_rows(f["cn"]):
            if len(r) < 10 or r[4] != "LA" or r[5] not in ("H", "S"):
                continue
            c = cands.setdefault(r[0], dict(name=r[1].strip(), party=party(r[2]), office=r[5], runs=[]))
            c["name"], c["party"] = r[1].strip(), party(r[2])   # latest cycle wins
            run = [int(r[3]) if r[3].isdigit() else cy, r[6].strip() or "00", r[8].strip()]
            if run not in c["runs"]:
                c["runs"].append(run)
    for cy, f in files.items():
        if f["ccl"]:
            for r in pipe_rows(f["ccl"]):
                if len(r) > 5 and r[0] in cands and r[5] in ("P", "A"):
                    links[r[3]] = r[0]
        if f["cm"]:
            for r in pipe_rows(f["cm"]):
                if len(r) > 10:
                    cmtes[r[0]] = dict(name=r[1].strip(), party=party(r[10]))

    # Operating expenditures of those committees; the latest filing of each report only.
    opex = []
    for cy, f in files.items():
        if not f["oppexp"]:
            continue
        rows = [r for r in pipe_rows(f["oppexp"]) if len(r) > 23 and r[0] in links and r[18] != "X"]
        latest = defaultdict(int)
        for r in rows:
            k = (r[0], r[2], r[3])
            latest[k] = max(latest[k], int(r[22] or 0))
        for r in rows:
            if int(r[22] or 0) != latest[(r[0], r[2], r[3])]:
                continue
            d = fec_date(r[12])
            try:
                a = float(r[13])
            except ValueError:
                continue
            if d:
                opex.append([r[0], d, a, r[8].strip(), r[15].strip(), r[4], r[20]])

    # Independent expenditures for or against those candidates.
    ie = []
    support = defaultdict(lambda: defaultdict(float))   # spender -> party -> dollars spent supporting, nationwide
    opposed = defaultdict(set)                          # spender -> parties it spent against, nationwide
    for cy, f in files.items():
        if not f["ie"]:
            continue
        with open(f["ie"], encoding="latin-1", newline="") as fh:
            rows = []
            for r in csv.DictReader(fh):
                try:
                    a = float(r["exp_amo"] or 0)
                except ValueError:
                    a = 0.0
                if r["sup_opp"] == "S":
                    support[r["spe_id"]][party(r["cand_pty_aff"])] += a
                elif r["sup_opp"] == "O":
                    opposed[r["spe_id"]].add(party(r["cand_pty_aff"]))
                if r["cand_id"] in cands:
                    rows.append(r)
        replaced = {(r["spe_id"], r["prev_file_num"]) for r in rows if r["prev_file_num"]}
        keep = {}
        for r in rows:
            if (r["spe_id"], r["file_num"]) in replaced:
                continue
            k = (r["spe_id"], r["tran_id"] or r["image_num"])
            if k not in keep or int(r["file_num"] or 0) > int(keep[k]["file_num"] or 0):
                keep[k] = r
        for r in keep.values():
            d = fec_date(r["exp_date"]) or fec_date(r["dissem_dt"]) or fec_date(r["receipt_dat"])
            try:
                a = float(r["exp_amo"])
            except ValueError:
                continue
            if d and r["sup_opp"] in ("S", "O"):
                ie.append([r["spe_id"], r["spe_nam"].strip(), r["cand_id"], r["sup_opp"], d, a, r["pay"].strip(),
                           r["pur"].strip(), r["image_num"], (r["ele_type"] or "")[:1]])
    spenders = {r[0] for r in ie}
    for k in spenders:
        cmtes.setdefault(k, dict(name="", party="OTH"))["lean"] = lean(support[k], opposed[k])
    out = dict(candidates=cands, links=links, committees={k: v for k, v in cmtes.items() if k in links or k in spenders},
               opex=opex, ie=ie)
    with gzip.open(OUT, "wt", encoding="utf-8") as fh:
        json.dump(out, fh)
    print(f"wrote {OUT.name}: {len(cands)} candidates, {len(links)} committees, {len(opex)} operating expenditures, "
          f"{len(ie)} independent expenditures", file=sys.stderr)


def lean(support, opposed):
    """Which side a group making independent expenditures is on, from all its spending nationwide: the party it
    spends at least 80% of its support money on; with no support spending, Republican if it only ever opposed
    Democrats; otherwise '?'. Spending against a Republican doesn't make a group Democratic: GOP groups attack
    Republicans in primaries."""
    tot = support.get("DEM", 0) + support.get("REP", 0)
    if tot > 0:
        if support.get("DEM", 0) >= 0.8 * tot:
            return "D"
        if support.get("REP", 0) >= 0.8 * tot:
            return "R"
        return "mix"
    return "R" if opposed == {"DEM"} else "?"


def load():
    if not OUT.exists():
        return None
    with gzip.open(OUT, "rt", encoding="utf-8") as fh:
        return json.load(fh)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    extract(ap.parse_args().refresh)


# ---- Joining FEC records to Secretary of State races ----

def general_day(year):
    """First Tuesday after the first Monday in November."""
    d = date(year, 11, 2)
    while d.weekday() != 1:
        d = d.replace(day=d.day + 1)
    return d


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def office_name(office, district):
    return "U. S. Senator" if office == "S" else f"U. S. Representative -- {ordinal(int(district or 0))} Congressional District"


def person_candidacies(fec, matcher, today=None):
    """FEC candidate id -> (SoS name key, that person's federal candidacies).

    The FEC name ("FIELDS, CLEO") is matched to SoS ballot names like a Board of Ethics filer, keeping only U.S. House
    or Senate candidacies of the same chamber. A cycle the FEC lists them as a candidate in but the SoS doesn't (the candidate registered but
    never made the ballot, or was elected unopposed and so never appeared on it) gets a placeholder candidacy on that
    year's general election day, with no result."""
    today = today or date.today()
    out = {}
    for cid, c in fec["candidates"].items():
        pref = "U. S. Senator" if c["office"] == "S" else "U. S. Representative"
        name = re.sub(TITLES, " ", c["name"])
        keys = [(k, [x for x in cs if x["office"].startswith(pref)]) for k, cs in matcher.match_keys(name, c["party"])]
        keys = [kc for kc in keys if kc[1]]
        cs = list({(x["office"], x["date"]): x for _, xs in keys for x in xs}.values())
        held = {int(x["date"][-4:]) for x in cs}
        for year, dist, status in c["runs"]:
            if status == "C" and not ({year, year - 1} & held):   # C: a statutory candidate that cycle   # LA's 2021 specials count for the 2020 cycle
                day = general_day(year)
                cs.append(dict(party=c["party"], office=office_name(c["office"], dist), outcome="", vote_pct=None,
                               date=day.strftime("%m/%d/%Y"), rank=0, party_office=False, placeholder=True))
        key = max(keys, key=lambda kc: len(kc[1]))[0] if keys else matcher_display(name)
        out[cid] = (key, cs)
    return out


TITLES = re.compile(r"\b(HON|HONORABLE|REV|LT ?COL|COL|GEN|CAPT(AIN)?|MAJ|RET|SEN|REP|MR|MRS|MS|DR)\b\.?", re.I)


def matcher_display(fec_name):
    """'FIELDS, CLEO' -> 'CLEO FIELDS'."""
    s = fec_name.strip()
    if "," in s:
        last, first = s.split(",", 1)
        if not re.fullmatch(r"\s*(JR|SR|II|III|IV)\.?\s*", first, re.I):
            s = first + " " + last
    return N(re.sub(TITLES, " ", s))
