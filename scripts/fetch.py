"""Download the inputs into .cache/ (skips files already there; pass --refresh to re-download).

- expenditures_yr<YEAR>.json.gz: every Louisiana Board of Ethics expenditure filed that year,
  from the `data-cache` release of doombot50/la-campaign-finance (the files that
  finance.charliestephens.xyz serves).
- la_candidacies_raw.json.gz: every Secretary of State candidacy (office, date, outcome, vote share),
  scraped nightly by the same repo.
- FEC bulk files for Louisiana's U.S. House and Senate races, cut down to .cache/fec_la.json.gz (see fec.py).

Usage:
    python scripts/fetch.py [--refresh]
"""
import argparse
import os
import sys
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
RELEASE = "https://github.com/doombot50/la-campaign-finance/releases/download/data-cache/"
RAW = "https://raw.githubusercontent.com/doombot50/la-campaign-finance/main/"
FIRST_YEAR = 2016


def get(url, path, refresh):
    if path.exists() and not refresh:
        return True
    try:
        print(f"downloading {path.name}", file=sys.stderr)
        urllib.request.urlretrieve(url, str(path) + ".part")
        os.replace(str(path) + ".part", path)
        return True
    except Exception as e:   # a year with no file yet
        print(f"  skipped: {e}", file=sys.stderr)
        return False


def main(refresh=False):
    CACHE.mkdir(exist_ok=True)
    for y in range(FIRST_YEAR, date.today().year + 1):
        # The current year's file grows, so always refresh it when asked.
        get(RELEASE + f"expenditures_yr{y}.json.gz", CACHE / f"expenditures_yr{y}.json.gz", refresh)
    if not get(RAW + "la_candidacies_raw.json.gz", CACHE / "la_candidacies_raw.json.gz", refresh):
        sys.exit("could not download la_candidacies_raw.json.gz")
    import fec   # FEC bulk files for Louisiana's U.S. House and Senate races
    fec.extract(refresh)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    main(ap.parse_args().refresh)
