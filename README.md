# California AI Legislation Tracker (2027–2028 session)

A static, filterable tracker of California bills that mention "artificial intelligence," with fields for analysis and links to third-party commentary. Hosted on GitHub Pages; the page can later be embedded in or moved to the California Policy Center website.

Live site: https://joffemd.github.io/ca_ai_bill_tracker/

## How it works

| What | Where | Who updates it |
|---|---|---|
| Official bill data (authors, topic, digest, status, last action) | `data/bills.json` | Automatically, nightly, from the Legislature's [bulk data downloads](https://downloads.leginfo.legislature.ca.gov/) |
| Your analysis, position, categories, outside links | `commentary/<BILL>.yml` (one file per bill) | You, by hand |
| The page | `site/index.html` | Rarely |
| Which phrases qualify a bill | `config.yml` | Rarely |

Every night a GitHub Action downloads the session database, adds any new bill whose text mentions a keyword, refreshes status on all tracked bills, creates an empty commentary file for each new bill, and redeploys the site. It never touches what you've written in `commentary/`.

Any commit (including an edit made in GitHub's web editor) also rebuilds and redeploys the site within a couple of minutes.

## Adding commentary or outside links

1. Open the bill's file in `commentary/`, e.g. `commentary/AB-1.yml`, and click the pencil icon.
2. Fill in the fields. Example:

```yaml
bill: AB-1
published: true
categories: ["Frontier model safety"]
position: Oppose          # Support, Oppose, Concerns, Watch, Neutral, or blank
priority: High            # High, Medium, Low, or blank
summary: ""
commentary: |
  AB 1 would add a "safety investment ratio" disclosure on top of the
  [Transparency in Frontier Artificial Intelligence Act](https://example.com) ...
commentary_author: Marc Joffe
commentary_date: 2027-01-12
third_party:
  - title: "Why California's ASSURE Act matters"
    source: "Example Institute"
    url: "https://example.org/article"
    date: 2027-01-10
    stance: Analysis
```

3. Commit. The site updates in a couple of minutes. If a file has a formatting problem, the build log (Actions tab) prints a warning naming the file.

Notes:
- `commentary` and `summary` accept Markdown, so links are written `[anchor text](https://url)`.
- Keep the two-space indentation under `third_party:` and the `|` after `commentary:`.
- Set `published: false` to hide a bill that matched the keyword but isn't really about AI.

## Adding a bill the keyword search missed

Copy `commentary/_TEMPLATE.yml.txt` to `commentary/<BILL>.yml` (e.g. `commentary/AB-123.yml`), fill in `bill: AB-123`, and commit. The next nightly run pulls its official data. To run the update immediately: Actions tab → "Update bills and deploy site" → Run workflow.

## Running locally

```
pip install -r requirements.txt
python scripts/update_bills.py     # refresh data/bills.json (downloads the session database)
python scripts/build.py            # writes _site/
python -m http.server -d _site 8000
```

## Embedding on another site

`_site/` is plain HTML plus `tracker.json`. All styles are scoped under `#ai-tracker`, so the `<div id="ai-tracker">` block and its script can be pasted into a CMS page; set `window.AI_TRACKER_DATA_URL` to the full URL of `tracker.json` if the data is hosted elsewhere. A CSV export is published at `tracker.csv`.

## Data notes

The initial list (23 measures, 2026-12-16) came from the leginfo bill search for "artificial intelligence" in the 2027–28 session. The Legislative Counsel's Digest text for that seed was condensed in a few places; the nightly update replaces it with the full official digest.
