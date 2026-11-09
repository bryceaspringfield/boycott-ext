# Boycott extensions

Two browser extensions built from one codebase, for Firefox (first) and Chrome:

| Extension | Lists | Source pages |
|---|---|---|
| BDS Boycott Helper | BDS consumer boycott, grassroots (organic) boycott, and pressure targets; the BDS divestment shortlist; AFSC's full divestment database (off by default); named organizations and outlets; every `.il` site | https://bdsmovement.net/Guide-to-BDS-Boycott, https://investigate.afsc.org/divest, https://investigate.afsc.org/all-companies, `00_common/input/named_orgs_bds.json` |
| Union Boycott Helper | The AFL-CIO boycott list | https://aflcio.org/boycott |

What each extension does, with every match computed in the browser and no request sent anywhere:

- **Badge.** A `!` on the toolbar icon on a listed company's site, a named organization or outlet, or any `.il` site; a checkmark on a supportive site.
- **Banner.** A dismissible bar with the entry's source link, source date, and alternatives: red on priority and grassroots boycott targets, with BDS's target graphic; yellow on pressure and divestment targets, which get a banner and blur only when their popup option is on; orange on named organizations and `.il` sites. A third option adds AFSC's full divestment database.
- **Search results.** On nine search engines, a result linking to a site which gets a banner is crossed out and labeled, or hidden when the user asks; a supportive site gets a green label.
- **Blur.** Product cards on shopping and travel pages (Amazon, Walmart, Target, eBay, Best Buy, Booking, Expedia, Airbnb, and any page marking products with schema.org) naming a consumer or grassroots boycott brand are blurred, with the reason, the source, an alternative, and a Show button.
- **Origin rule.** An entry limited to one country of manufacture (the AFL-CIO's Nabisco snacks made in Mexico) blurs a product unless the card, or the product page, states another country; a product stating no origin is blurred, with a note that the page does not say where it was made.
- **Popup and list page.** The current site's standing and settings; the full list with a source link and date on every row.

## Files

| Path | Description |
|---|---|
| `20_extension/code/ext/` | The extension code shared by both lists and both browsers |
| `10_lists/code/refresh.py` | Fetches the three source pages and writes `10_lists/output/source_<name>.json`; each entry keeps its source URL, the day the source last listed it (`source_date`), and the first such day (`first_seen`) |
| `00_common/input/named_orgs_bds.json`, `00_common/input/named_orgs_labor.json` | Editable: the organizations and outlets to warn on or mark supportive. Rows with `status` "proposed" await Bryce; `include_proposed: false` ships only the rows he named |
| `00_common/input/brands.json` | Editable: each entry's domains, the product brands blurred, and the alternatives suggested, keyed by the entry's name as its source prints it |
| `10_lists/code/enrich_domains.py` | Finds each AFSC company's official website: its stock tickers from its AFSC page, then Wikidata's official website (P856) for the item listing the ticker, else a Wikidata name search kept only when the description names a business; cached in `10_lists/output/company_domains.json` |
| `20_extension/code/build.py` | Writes `20_extension/output/<list>-<browser>/` and the packages `20_extension/output/<list>-firefox-<version>.xpi` and `20_extension/output/<list>-chrome-<version>.zip`; the version is the date of the lists |
| `20_extension/code/test_ext.py` | Loads each build in headless Chromium and Firefox and checks badges, banners, and blurs on local pages |
| `99_overall/code/refresh_daily.sbatch` | The daily cluster job: refresh, build, test, commit, and push when a list changed; one status line in `99_overall/output/logs/status.txt` |

## Use

```bash
PY=/home/baspring/.conda/envs/browser/bin/python3
$PY -I 10_lists/code/refresh.py && $PY -I 20_extension/code/build.py          # fetch the lists and build the four packages
bash ~/.claude/skills/efficiency/autosub.sh 99_overall/code/refresh_daily.sbatch   # start the daily job once; each run submits the next
```

To try an extension: in Firefox, `about:debugging#/runtime/this-firefox`, Load Temporary Add-on, then pick `20_extension/output/bds-firefox/manifest.json`;
in Chrome, `chrome://extensions`, Developer mode, Load unpacked, then pick `20_extension/output/bds-chrome/`. Nothing goes to the add-on stores until Bryce approves.
