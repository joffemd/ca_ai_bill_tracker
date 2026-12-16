# California AI Legislation Tracker (2027–2028 session)

A static, filterable tracker of California bills that mention "artificial intelligence," with fields for analysis and links to third-party commentary. Hosted on GitHub Pages; the page can later be embedded in or moved to the California Policy Center website.

Live site: https://joffemd.github.io/ca_ai_bill_tracker/

## How it works

| What | Where | Who updates it |
|---|---|---|
| Your analysis, position, categories, outside links | `tracker.xlsx` on Marc's OneDrive | You, in Excel |
| Official bill data (topic, authors, status, digest, last action) | `data/bills.json`, with a plain list in `data/bills.csv` | Automatically, nightly, from the Legislature's [bulk data downloads](https://downloads.leginfo.legislature.ca.gov/) |
| The page | `site/index.html` | Rarely |
| Which phrases qualify a bill | `config.yml` | Rarely |

A GitHub Action runs every hour. It downloads `tracker.xlsx` through a OneDrive "anyone with the link can view" share (the link is stored as the repository secret `ONEDRIVE_URL`), merges it with the official data, and redeploys the site. Once a night it also refreshes the official data and adds any new bill whose text mentions a keyword. New bills appear on the site automatically; add a row for one in the spreadsheet when you want to comment on it. `data/bills.csv` lists every tracked bill, so you can see what's new.

To publish a change immediately instead of waiting for the hourly run: Actions tab → "Update bills and deploy site" → Run workflow.

## The spreadsheet

Columns are matched by header name, so order doesn't matter and extra columns are ignored.

**Bills** sheet, one row per bill: `Bill` (e.g. AB-1; "AB 1" also works), `Show on site` (Yes/No, blank = Yes), `Categories` (separated by semicolons), `Position` (Support, Oppose, Concerns, Watch, Neutral), `Priority` (High, Medium, Low), `Summary`, `Commentary`, `Commentary author`, `Commentary date`. Optional `Topic` and `Authors` are shown only for a bill whose official data hasn't arrived yet.

In Summary and Commentary, Alt+Enter starts a new paragraph and links are written `[anchor text](https://address)`.

**Outside Commentary** sheet, one row per link: `Bill`, `Title`, `Source`, `URL` (required), `Date`, `Stance` (Support, Oppose, Neutral, Analysis).

If something can't be read (a bad bill number, a link with no URL), the run still publishes and the problem appears as a yellow warning on the run's page under the Actions tab. If the spreadsheet can't be downloaded at all, the run fails and the site stays as it was.

## Running locally

```
pip install -r requirements.txt
ONEDRIVE_URL=<share link> python scripts/fetch_sheet.py   # or copy tracker.xlsx into the folder
python scripts/update_bills.py     # refresh data/bills.json (downloads the session database)
python scripts/build.py            # writes _site/
python -m http.server -d _site 8000
```

## Embedding on another site

`_site/` is plain HTML plus `tracker.json`. All styles are scoped under `#ai-tracker`, so the `<div id="ai-tracker">` block and its script can be pasted into a CMS page; set `window.AI_TRACKER_DATA_URL` to the full URL of `tracker.json` if the data is hosted elsewhere. A CSV export is published at `tracker.csv`.
