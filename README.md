# Louisiana consultant race lookup

Pick political consultants that Louisiana Democrats hire and see every race they were paid on: U.S. House and Senate, statewide, legislative, major city and parish, judicial and other local races, from 2016 on. Every payment links to the Board of Ethics or FEC filing it came from.

The page is static: `index.html` + `app.js` read `data.js`, and load `receipts.js` the first time a row's payments are opened.

## Rebuilding

```sh
python scripts/fetch.py            # downloads inputs into .cache/ (add --refresh for newer filings; about 400 MB of FEC files)
python scripts/build.py            # writes data.js and receipts.js
python -m unittest discover tests  # matcher, race-assignment, PAC-description and FEC cases
```

No third-party packages are needed.

## Data

- **Payments:** Louisiana Board of Ethics expenditure files, one per year from 2016, from the `data-cache` release of [la-campaign-finance](https://github.com/doombot50/la-campaign-finance) (the data behind finance.charliestephens.xyz). Every state and local committee, all parties.
- **Federal payments:** FEC bulk files for each two-year cycle from 2016 (`cn`, `ccl`, `cm`, `oppexp` and `independent_expenditure`), from fec.gov's bulk downloads (its storage bucket when fec.gov can't be reached). Every Louisiana U.S. House and Senate candidate's principal and authorized committees, plus independent expenditures by anyone for or against them.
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
| `scripts/fec.py` | Downloads the FEC bulk files and keeps Louisiana's federal candidates, their committees' operating expenditures and the independent expenditures about them in `.cache/fec_la.json.gz`; matches each FEC candidate to their SoS federal candidacies |
| `scripts/mixes.py` | "Often hired with" on the firm cards: which firms Democratic campaigns paid together (each at least $5K, same race, the candidate's own campaign), and each firm's main role from its payment descriptions |
| `scripts/build.py` | Keeps the firms Democrats use, ties every payment to a race (or keeps it as not tied), checks totals, writes `data.js` and `receipts.js` |

- **Which firms:** any consultant paid by a DEM committee, or by a no-party PAC that doesn't lean Republican (the same lean rule as the seating chart). All of those firms' payments are kept, so Republican clients show too; the page's client filter starts on Democratic.
- **Matching a committee to a candidate:** the filer name, its nickname ("William (Billy) Nungesser"), middle names used as first names ("Julious Collin Sims" ran as "Collin Sims"), initials ("J P Morrell") and short first names ("Ed" for "Edward"), each also matched to SoS names with the same first and last name whose middle initials fit. The candidacies of every name that fits are combined. Loose matches must not cross party lines; exact names can, since candidates switch parties.
- **Assigning a payment:** the candidate's next election (party committee seats skipped) on or after the payment date minus 45 days, at most three years ahead. Primary, general and runoff are one race (office + year).
- **PAC and party spending:** tied to a race when `overrides/committees.csv` links the PAC to a candidate; when it is a ballot-measure committee (its name says proposition, amendment, tax, millage and the like, or it is listed in `overrides/ballot.csv`), which goes to the election date its money went toward most; or when a payment's description names one candidate on an upcoming ballot ("Direct Mail JB Edwards", "Anti Seabaugh"). Description matches keep to the committee's side of the aisle unless the description says against, ignore a candidate when a different first name stands beside the last name, and tie nothing when a description names several candidates. Caucus committees only look at their chamber's races. On the page these rows say "For" or "Against" the candidate, and "named in filing" when the link came from a description.
- **Not tied to a race:** other PAC and party spending, candidate committees with no ballot-name match, and officeholders with no election ahead. They are kept in the data and shown when the page's "Include spending not tied to a race" box is ticked.
- **Federal races:** a candidate's FEC name ("FIELDS, CLEO") is matched to SoS names like an Ethics filer, keeping only U.S. House or Senate candidacies. Operating expenditures (memo entries left out; only the latest version of each amended report) go to the candidate's next federal race, up to six years ahead for the Senate. Independent expenditures go to the race of the candidate they were for or against, marked "independent expenditure"; a group counts as Democratic-side when it's a Democratic committee or puts at least 80% of its support money nationwide behind Democrats (spending against Republicans doesn't count, since GOP groups attack Republicans in primaries). An FEC-only payee counts as a consultant when its name reads like a firm, or when it is an organization and most of what it was paid was for consulting, media, polling, mail or similar work. A cycle where the FEC lists someone as a candidate but the SoS never listed them (elected unopposed, or off the ballot) is a race with no result. State committees' payments are never tied to federal races. Louisiana's closed party primaries (from 2026, and Congress in 2008-10) are folded into the office, so primary, runoff and general are one race.
- **Check:** the build fails if any firm's rows don't add back up to its payments.

## Known gaps

- Federal: subvendor detail filed as memo entries is left out, so money a firm passed to others still counts as paid to the firm and subcontractors don't show. Independent expenditures are deduplicated by spender and transaction id; a group that reports the same spending on a 24/48-hour notice and its regular report under different ids can be counted twice. Party coordinated expenditures (Schedule F) and leadership PACs are not included.
- PAC and party spending on slate mailers, or with descriptions that don't name a candidate, is not tied to a race.
- Namesakes: when two people share a ballot name the matcher can pick the wrong one; fix it with a `self` row in `overrides/committees.csv`.
- Amounts paid to a firm include media and mail passed through it, so they are not fees. Subcontracted work is invisible.
