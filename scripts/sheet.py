"""Read the tracker spreadsheet (tracker.xlsx, kept on OneDrive).

Sheet "Bills": one row per bill; columns are matched by header name.
Sheet "Outside Commentary": one row per third-party link.
"""
import datetime as dt
import re

from openpyxl import load_workbook

BILLS = "Bills"
LINKS = "Outside Commentary"
HELP = "Instructions"

LINK_COLS = ["Bill", "Title", "Source", "URL", "Date", "Stance"]
POSITIONS = ["Support", "Oppose", "Concerns", "Watch", "Neutral"]
PRIORITIES = ["High", "Medium", "Low"]
def norm_bill(v):
    """'ab 123', 'AB123', 'AB-0123' -> 'AB-123'. Returns '' if not a bill number."""
    m = re.match(r"^\s*([A-Za-z]+)\s*[-\s]?\s*0*(\d+)\s*$", str(v or ""))
    return f"{m.group(1).upper()}-{int(m.group(2))}" if m else ""


def _text(v):
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    return str(v).strip()


def _headers(ws):
    return {str(c.value).strip(): c.column for c in ws[1] if c.value}


def read(path):
    """Return (rows, links, problems). rows: {bill_id: dict of editable fields + any typed topic/authors}."""
    wb = load_workbook(path, data_only=True)
    problems = []
    ws = wb[BILLS]
    h = _headers(ws)
    if "Bill" not in h:
        problems.append("Bills sheet has no 'Bill' column")
        return {}, [], problems
    get = lambda r, k: _text(ws.cell(row=r, column=h[k]).value) if k in h else ""
    rows = {}
    for r in range(2, ws.max_row + 1):
        raw = get(r, "Bill")
        if not raw:
            continue
        bid = norm_bill(raw)
        if not bid:
            problems.append(f"Bills row {r}: '{raw}' is not a bill number (use e.g. AB-12)")
            continue
        if bid in rows:
            problems.append(f"Bills row {r}: {bid} appears more than once; using the first row")
            continue
        pos = get(r, "Position").title()
        if pos and pos not in POSITIONS:
            problems.append(f"Bills row {r} ({bid}): unknown position '{pos}'")
        rows[bid] = {
            "row": r,
            "published": get(r, "Show on site").lower() not in ("no", "n", "false", "hide", "0"),
            "categories": [c.strip() for c in re.split(r"[;\n]", get(r, "Categories")) if c.strip()],
            "position": pos if pos in POSITIONS else "",
            "priority": get(r, "Priority").title(),
            "summary": get(r, "Summary"),
            "commentary": get(r, "Commentary"),
            "commentary_author": get(r, "Commentary author"),
            "commentary_date": get(r, "Commentary date")[:10],
            "topic": get(r, "Topic"),
            "authors": get(r, "Authors"),
        }
    links = []
    if LINKS in wb.sheetnames:
        wl = wb[LINKS]
        lh = _headers(wl)
        lget = lambda r, k: _text(wl.cell(row=r, column=lh[k]).value) if k in lh else ""
        for r in range(2, wl.max_row + 1):
            raw = lget(r, "Bill")
            url = lget(r, "URL")
            if not raw and not url:
                continue
            bid = norm_bill(raw)
            if not bid:
                problems.append(f"Outside Commentary row {r}: '{raw}' is not a bill number")
                continue
            if not url.lower().startswith("http"):
                problems.append(f"Outside Commentary row {r} ({bid}): URL missing or not a web address")
                continue
            links.append({"bill": bid, "title": lget(r, "Title") or url, "source": lget(r, "Source"),
                          "url": url, "date": lget(r, "Date")[:10], "stance": lget(r, "Stance").title()})
            if bid not in rows:
                problems.append(f"Outside Commentary row {r}: {bid} is not on the Bills sheet")
    return rows, links, problems
