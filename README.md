# Louisiana consultant race lookup

Pick political consultants that Louisiana Democrats hire and see every race they were paid on: legislative, statewide, major city and parish, judicial and other local races, from 2016 on. Every payment links to the Board of Ethics filing it came from.

The page is static: `index.html` + `app.js` read `data.js`, and load `receipts.js` the first time a row's payments are opened.

## Rebuilding

```sh
python scripts/fetch.py            # downloads inputs into .cache/ (add --refresh for newer filings)
python scripts/build.py            # writes data.js and receipts.js
python -m unittest discover tests  # matcher, race-assignment and PAC-description cases
```

No third-party packages are needed.

## Data

- **Payments:** Louisiana Board of Ethics expenditure files, one per year from 2016, from the `data-cache` release of [la-campaign-finance](https://github.com/doombot50/la-campaign-finance) (the data behind finance.charliestephens.xyz). Every state and local committee, all parties.
- **Races and results:** `la_candidacies_raw.json.gz` from the same repo: every Secretary of State candidacy with office, date, outcome and vote share.

## How it works

| File | Role |
|---|---|
| `scripts/fetch.py` | Downloads the yearly expenditure files and the SoS candidacies into `.cache/` |
| `scripts/firms.py`, `scripts/classify.py` | Which payees are consultants, and one name per firm. Started as a copy of the seating chart's rules in [consultants](https://github.com/doombot50/consultants); this repo keeps its own copy |
| `scripts/races.py` | Matches a committee to its candidate's SoS candidacies, assigns a payment to a race, gives each race a level and a result |
| `scripts/pacs.py` | Ties PAC, party and ballot-committee spending to races: the hand-kept lists, ballot committees, and candidates named in payment descriptions |
| `overrides/committees.csv` | Hand-kept links: a candidate committee's SoS name when the matcher misses or picks a namesake (`self`), and single-candidate PACs (`for` / `against`, with optional dates) |
| `overrides/ballot.csv` | Ballot-measure committees whose names don't say so, with an optional label |
| `scripts/build.py` | Keeps the firms Democrats use, ties every payment to a race (or keeps it as not tied), checks totals, writes `data.js` and `receipts.js` |

- **Which firms:** any consultant paid by a DEM committee, or by a no-party PAC that doesn't lean Republican (the same lean rule as the seating chart). All of those firms' payments are kept, so Republican clients show too; the page's client filter starts on Democratic.
- **Matching a committee to a candidate:** the filer name, its nickname ("William (Billy) Nungesser"), middle names used as first names ("Julious Collin Sims" ran as "Collin Sims"), initials ("J P Morrell") and short first names ("Ed" for "Edward"), each also matched to SoS names with the same first and last name whose middle initials fit. The candidacies of every name that fits are combined. Loose matches must not cross party lines; exact names can, since candidates switch parties.
- **Assigning a payment:** the candidate's next election (party committee seats skipped) on or after the payment date minus 45 days, at most three years ahead. Primary, general and runoff are one race (office + year).
- **PAC and party spending:** tied to a race when `overrides/committees.csv` links the PAC to a candidate; when it is a ballot-measure committee (its name says proposition, amendment, tax, millage and the like, or it is listed in `overrides/ballot.csv`), which goes to the election date its money went toward most; or when a payment's description names one candidate on an upcoming ballot ("Direct Mail JB Edwards", "Anti Seabaugh"). Description matches keep to the committee's side of the aisle unless the description says against, ignore a candidate when a different first name stands beside the last name, and tie nothing when a description names several candidates. Caucus committees only look at their chamber's races. On the page these rows say "For" or "Against" the candidate, and "named in filing" when the link came from a description.
- **Not tied to a race:** other PAC and party spending, candidate committees with no ballot-name match, and officeholders with no election ahead. They are kept in the data and shown when the page's "Include spending not tied to a race" box is ticked.
- **Check:** the build fails if any firm's rows don't add back up to its payments.

## Known gaps

- Federal races (U.S. House and Senate) report to the FEC and are not included yet.
- PAC and party spending on slate mailers, or with descriptions that don't name a candidate, is not tied to a race.
- Namesakes: when two people share a ballot name the matcher can pick the wrong one; fix it with a `self` row in `overrides/committees.csv`.
- Amounts paid to a firm include media and mail passed through it, so they are not fees. Subcontracted work is invisible.
