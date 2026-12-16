"""Read and update the tracker spreadsheet (tracker.xlsx).

Sheet "Bills": one row per bill. Gray-headed columns are filled in
automatically from the Legislature's data each night; yellow-headed columns
are yours.
Sheet "Outside Commentary": one row per third-party link.
"""
import datetime as dt
import re

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

BILLS = "Bills"
LINKS = "Outside Commentary"
HELP = "Instructions"

# (header, width, auto-filled?)
BILL_COLS = [
    ("Bill", 10, False),
    ("Show on site", 9, False),
    ("Topic", 42, True),
    ("Authors", 22, True),
    ("Stage", 13, True),
    ("Last action date", 12, True),
    ("Last action", 34, True),
    ("Categories", 24, False),
    ("Position", 11, False),
    ("Priority", 9, False),
    ("Summary", 40, False),
    ("Commentary", 70, False),
    ("Commentary author", 16, False),
    ("Commentary date", 12, False),
    ("Leginfo link", 30, True),
]
LINK_COLS = [("Bill", 10), ("Title", 50), ("Source", 26), ("URL", 50), ("Date", 12), ("Stance", 11)]
POSITIONS = ["Support", "Oppose", "Concerns", "Watch", "Neutral"]
PRIORITIES = ["High", "Medium", "Low"]
STANCES = ["Support", "Oppose", "Neutral", "Analysis"]

FONT = "Arial"
AUTO_FILL = PatternFill("solid", fgColor="D9D9D9")
EDIT_FILL = PatternFill("solid", fgColor="FFF2CC")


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


def _style_header(ws, cols, auto=None):
    for i, col in enumerate(cols, 1):
        name, width = col[0], col[1]
        c = ws.cell(row=1, column=i, value=name)
        c.font = Font(name=FONT, bold=True)
        c.fill = AUTO_FILL if (auto and col[2]) else EDIT_FILL
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[c.column_letter].width = width
        if auto and col[2]:
            c.comment = Comment("Filled automatically from leginfo each night. Edits here are overwritten.", "tracker")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions


def _validations(ws_bills, ws_links):
    h = _headers(ws_bills)
    def dv(ws, col, options):
        v = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
        v.error = "Choose from the list or leave blank"
        ws.add_data_validation(v)
        letter = ws.cell(row=1, column=col).column_letter
        v.add(f"{letter}2:{letter}2000")
    dv(ws_bills, h["Show on site"], ["Yes", "No"])
    dv(ws_bills, h["Position"], POSITIONS)
    dv(ws_bills, h["Priority"], PRIORITIES)
    dv(ws_links, 6, STANCES)


INSTRUCTIONS = [
    ("How this workbook works", True),
    ("Each row on the Bills sheet is one bill on the tracker. Each row on the Outside Commentary sheet is one link to third-party commentary.", False),
    ("Gray column headers are filled in automatically from the Legislature's data every night. Anything you type in them is overwritten.", False),
    ("Yellow column headers are yours to fill in. The nightly update never changes them.", False),
    ("", False),
    ("Bills sheet", True),
    ("Bill: bill number such as AB-1, SB-30, ACA-1. 'AB 1' or 'AB1' also works.", False),
    ("Show on site: Yes or No. Blank means Yes. Use No to hide a bill that mentions AI only in passing.", False),
    ("Categories: one or more tags separated by semicolons, e.g. Frontier model safety; Taxes & fees. These drive the Category filter.", False),
    ("Position: Support, Oppose, Concerns, Watch, Neutral, or blank.  Priority: High, Medium, Low, or blank.", False),
    ("Summary and Commentary: plain text. Start a new paragraph with Alt+Enter (Option+Return on a Mac). Write a link as [anchor text](https://address).", False),
    ("Commentary date: any Excel date.", False),
    ("To add a bill the keyword search missed, add a row with just the bill number. Its official data appears after the next update.", False),
    ("", False),
    ("Outside Commentary sheet", True),
    ("One row per link. Bill must match a bill number on the Bills sheet. URL is required; Title, Source, Date and Stance are optional. Stance: Support, Oppose, Neutral, Analysis.", False),
    ("Example row (format only):  SB-30 | Why California should limit AI training on personal data | Example Policy Institute | https://example.org/sb30 | 1/15/2027 | Analysis", False),
    ("", False),
    ("Publishing changes", True),
    ("On GitHub, open the repository, choose Add file > Upload files, drag in this file (keep the name tracker.xlsx), and click Commit changes. The site updates in about two minutes.", False),
    ("Always download the latest copy from GitHub before editing, because the nightly update adds new bills to it.", False),
]


def create(path, bills, commentary):
    """Create a new workbook. bills: official records; commentary: {bill_id: dict} of editable fields."""
    wb = Workbook()
    ws = wb.active
    ws.title = BILLS
    _style_header(ws, BILL_COLS, auto=True)
    wl = wb.create_sheet(LINKS)
    _style_header(wl, LINK_COLS)
    wh = wb.create_sheet(HELP)
    wh.column_dimensions["A"].width = 120
    for i, (t, bold) in enumerate(INSTRUCTIONS, 1):
        c = wh.cell(row=i, column=1, value=t)
        c.font = Font(name=FONT, bold=bold, size=12 if bold else 10)
        c.alignment = Alignment(wrap_text=True)
    _validations(ws, wl)
    wb.save(path)
    sync_official(path, bills, commentary)


def _write_official(ws, h, r, b):
    vals = {
        "Topic": b.get("topic", ""),
        "Authors": ", ".join(b.get("authors", [])),
        "Stage": b.get("stage", ""),
        "Last action date": dt.date.fromisoformat(b["last_action_date"]) if b.get("last_action_date") else None,
        "Last action": b.get("last_action", ""),
        "Leginfo link": b.get("links", {}).get("bill", ""),
    }
    for k, v in vals.items():
        c = ws.cell(row=r, column=h[k], value=v)
        c.font = Font(name=FONT, size=10, color="595959")
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if k == "Last action date":
            c.number_format = "m/d/yyyy"
        if k == "Leginfo link" and v:
            c.hyperlink = v
            c.value = "leginfo"
            c.font = Font(name=FONT, size=10, color="0563C1", underline="single")


def sync_official(path, bills, new_commentary=None):
    """Write official fields into existing rows and append rows for bills not yet in the sheet.
    Never deletes rows or touches the editable columns of existing rows. Returns ids added."""
    wb = load_workbook(path)
    ws = wb[BILLS]
    h = _headers(ws)
    rows = {}
    last = 1
    for r in range(2, ws.max_row + 1):
        bid = norm_bill(ws.cell(row=r, column=h["Bill"]).value)
        if bid:
            rows[bid] = r
            last = r
        elif any(ws.cell(row=r, column=c).value not in (None, "") for c in h.values()):
            last = r
    added = []
    for b in bills:
        r = rows.get(b["id"])
        if not r:
            last += 1
            r = last
            added.append(b["id"])
            ws.cell(row=r, column=h["Bill"], value=b["id"]).font = Font(name=FONT, bold=True, size=10)
            ws.cell(row=r, column=h["Show on site"], value="Yes").font = Font(name=FONT, size=10)
            for k, v in ((new_commentary or {}).get(b["id"]) or {}).items():
                if k in h and v not in (None, ""):
                    c = ws.cell(row=r, column=h[k], value=v)
                    c.font = Font(name=FONT, size=10)
                    c.alignment = Alignment(wrap_text=True, vertical="top")
                    if isinstance(v, dt.date):
                        c.number_format = "m/d/yyyy"
        _write_official(ws, h, r, b)
    ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(h)).column_letter}{max(last, 2)}"
    wb.save(path)
    return added


def read(path):
    """Return (rows, links, problems). rows: {bill_id: dict of editable fields + any typed topic/authors}."""
    wb = load_workbook(path, data_only=True)
    problems = []
    ws = wb[BILLS]
    h = _headers(ws)
    missing = [c[0] for c in BILL_COLS if c[0] not in h]
    if missing:
        problems.append(f"Bills sheet is missing column(s): {', '.join(missing)}")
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
