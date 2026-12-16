# California AI Legislation Tracker (2027–2028 session)

A static, filterable tracker of California bills that mention "artificial intelligence," with fields for analysis and links to third-party commentary. Hosted on GitHub Pages; the page can later be embedded in or moved to the California Policy Center website.

Live site: https://joffemd.github.io/ca_ai_bill_tracker/

## How it works

| What | Where | Who updates it |
|---|---|---|
| Your analysis, position, categories, outside links | `tracker.xlsx` (yellow columns) | You |
| Official bill data (topic, authors, stage, last action) | `tracker.xlsx` gray columns and `data/bills.json` | Automatically, from the Legislature's [bulk data downloads](https://downloads.leginfo.legislature.ca.gov/) |
| The page | `site/index.html` | Rarely |
| Which phrases qualify a bill | `config.yml` | Rarely |

Every night, and after every upload, a GitHub Action downloads the session database, adds a row to `tracker.xlsx` for any new bill whose text mentions a keyword, refreshes the gray columns for every bill, and redeploys the site. It never changes the yellow columns.

## Editing the spreadsheet

1. On GitHub, click `tracker.xlsx`, then the download button, so you start from the latest copy (the nightly update adds rows).
2. Edit in Excel. The **Instructions** tab explains each column. In short:
   - **Bills** sheet, one row per bill: Show on site (Yes/No), Categories (separated by semicolons), Position, Priority, Summary, Commentary, Commentary author, Commentary date.
   - Commentary: start a new paragraph with Alt+Enter; write links as `[anchor text](https://address)`.
   - **Outside Commentary** sheet, one row per link: Bill, Title, Source, URL, Date, Stance.
   - To add a bill, type its number (e.g. `AB-123`) in a new row. It appears on the site right away and its official data is filled in by the update that runs after the upload.
3. Upload: on the repo's main page choose **Add file → Upload files**, drag in `tracker.xlsx` (same name), and click **Commit changes**. The site updates in about two minutes.

If something in the sheet can't be read (a bad bill number, a link with no URL), the run still publishes and the problem appears as a yellow warning on the run's page under the Actions tab.

## Running locally

```
pip install -r requirements.txt
python scripts/update_bills.py     # refresh data/bills.json and tracker.xlsx (downloads the session database)
python scripts/build.py            # writes _site/
python -m http.server -d _site 8000
```

## Embedding on another site

`_site/` is plain HTML plus `tracker.json`. All styles are scoped under `#ai-tracker`, so the `<div id="ai-tracker">` block and its script can be pasted into a CMS page; set `window.AI_TRACKER_DATA_URL` to the full URL of `tracker.json` if the data is hosted elsewhere. A CSV export is published at `tracker.csv`.

## Data notes

The initial list (23 measures, 2026-12-16) came from the leginfo bill search for "artificial intelligence" in the 2027–28 session. The Legislative Counsel's Digest text for that seed was condensed in a few places; the nightly update replaces it with the full official digest.
