#!/usr/bin/env python3
"""Refresh data/bills.json from the California Legislature's public bulk data
(https://downloads.leginfo.legislature.ca.gov/).

The Legislature publishes the full session database as pubinfo_<year>.zip,
made of tab-delimited .dat tables plus .lob files holding each bill version's
XML. This script:

  1. downloads the current session zip,
  2. finds every bill whose text (any version) contains one of the keywords
     in config.yml, plus any bill listed in tracker.xlsx,
  3. rebuilds the official fields for those bills (authors, topic, digest,
     status, last action), and
  4. writes data/bills.json and updates the gray (official) columns of
     tracker.xlsx, adding a row for each newly found bill.

Bills already in data/bills.json are never dropped, even if a later
amendment removes the keyword.

Usage:
  python scripts/update_bills.py            # normal run
  python scripts/update_bills.py --inspect  # print what the download contains
  python scripts/update_bills.py --zip path/to/pubinfo_2027.zip
"""
import argparse
import datetime as dt
import html
import io
import json
import os
import re
import sys
import tempfile
import zipfile

import requests
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheet  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOWNLOADS = "https://downloads.leginfo.legislature.ca.gov/"
LEGINFO = "https://leginfo.legislature.ca.gov/faces/"

# Column layouts of the pubinfo tables (see the Legislature's pubinfo schema).
COLS = {
    "BILL_TBL": ["bill_id", "session_year", "session_num", "measure_type", "measure_num", "measure_state",
                 "chapter_year", "chapter_type", "chapter_session_num", "chapter_num", "latest_bill_version_id",
                 "active_flg", "trans_uid", "trans_update", "current_location", "current_secondary_loc",
                 "current_house", "current_status", "days_31st_in_print"],
    "BILL_VERSION_TBL": ["bill_version_id", "bill_id", "version_num", "bill_version_action_date",
                         "bill_version_action", "request_num", "subject", "vote_required", "appropriation",
                         "fiscal_committee", "local_program", "substantive_changes", "urgency", "taxlevy",
                         "bill_xml", "active_flg", "trans_uid", "trans_update"],
    "BILL_VERSION_AUTHORS_TBL": ["bill_version_id", "type", "house", "name", "contribution",
                                 "committee_members", "active_flg", "trans_uid", "trans_update",
                                 "primary_author_flg"],
    "BILL_HISTORY_TBL": ["bill_id", "bill_history_id", "action_date", "action", "trans_uid",
                         "trans_update_dt", "action_sequence", "action_code", "action_status",
                         "primary_location", "secondary_location", "ternary_location", "end_status"],
}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def load_config():
    p = os.path.join(ROOT, "config.yml")
    cfg = yaml.safe_load(open(p)) if os.path.exists(p) else {}
    cfg.setdefault("session_start_year", 2027)
    cfg.setdefault("keywords", ["artificial intelligence"])
    return cfg


def split_fields(line):
    out = []
    for v in line.split("\t"):
        v = v.strip("\r")
        if v == "NULL" or v == "":
            out.append(None)
        elif len(v) >= 2 and v[0] == "`" and v[-1] == "`":
            out.append(v[1:-1])
        else:
            out.append(v)
    return out


def parse_dat(raw, table, cols=None):
    """Parse a pubinfo .dat file: one record per line, tab separated, strings
    wrapped in backticks, numbers and dates bare, NULL for null. A string value
    containing a newline continues onto the next line, so short lines are joined."""
    cols = cols or COLS[table]
    rows, buf = [], ""
    for line in raw.decode("utf-8", errors="replace").split("\n"):
        buf = buf + "\n" + line if buf else line
        if buf.count("\t") + 1 < len(cols):
            continue
        vals = split_fields(buf)
        buf = ""
        rows.append(dict(zip(cols, vals + [None] * (len(cols) - len(vals)))))
    return [r for r in rows if any(r.values())]


def location_names(z):
    """Map location codes (e.g. committee codes) to their descriptions using LOCATION_CODE_TBL."""
    m = member(z, "LOCATION_CODE_TBL.dat")
    names = {}
    if not m:
        return names
    for line in z.read(m).decode("utf-8", "replace").split("\n"):
        vals = [v for v in split_fields(line) if v]
        strs = [v for v in vals if not re.match(r"^[\d\-: .]+$", v)]
        if len(strs) >= 2:
            desc = max(strs, key=len)
            for v in strs:
                if v != desc and len(v) <= 12:
                    names.setdefault(v, desc)
    return names


def member(z, name):
    """Find a zip member case-insensitively by base name."""
    low = name.lower()
    for n in z.namelist():
        if os.path.basename(n).lower() == low:
            return n
    return None


def download(url, dest):
    log("Downloading", url)
    with requests.get(url, stream=True, timeout=600, headers={"User-Agent": "ca-ai-bill-tracker (github.com/joffemd/ca_ai_bill_tracker)"}) as r:
        r.raise_for_status()
        n = 0
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                n += len(chunk)
    log(f"  {n / 1e6:.1f} MB")


def xml_text(raw):
    s = raw.decode("utf-8", errors="replace")
    return s


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def digest_of(xml):
    m = re.search(r"<[^>]*DigestText[^>]*>(.*?)</[^>]*DigestText>", xml, re.S)
    if not m:
        return ""
    paras = re.findall(r"<p[^>]*>(.*?)</p>", m.group(1), re.S) or [m.group(1)]
    return " ".join(strip_tags(p) for p in paras if strip_tags(p))


def iso(d):
    if not d:
        return ""
    d = d.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return dt.datetime.strptime(d[:26], fmt).date().isoformat()
        except ValueError:
            pass
    return d[:10]


def bill_label(measure_type, num):
    return f"{measure_type}-{int(num)}"


def stage_of(bill, history):
    status = (bill.get("current_status") or "").lower()
    state = (bill.get("measure_state") or "").lower()
    acts = " ".join((h.get("action") or "").lower() for h in history)
    if bill.get("chapter_num") or "chaptered by secretary of state" in acts:
        return "Chaptered"
    if "vetoed" in acts and "veto" in status or status.startswith("vetoed"):
        return "Vetoed"
    if bill.get("measure_type", "").endswith("R") or bill.get("measure_type") in ("SR", "HR", "SCR", "ACR", "SJR", "AJR"):
        if "adopted" in acts or "adopted" in status:
            return "Adopted"
    if "dead" in status or "died" in acts or "inactive" in status:
        return "Dead"
    if "enrolled" in status or "enrolled and presented" in acts:
        return "Passed Legislature"
    origin = "assembly" if bill.get("measure_type", "").startswith("A") else "senate"
    other = "senate" if origin == "assembly" else "assembly"
    if f"in {other}" in acts or re.search(r"\bpassed\b.*\bto (the )?" + other, acts):
        return "In second house"
    if "committee" in status or "referred to com" in acts or "re-referred" in acts or "hearing" in status:
        return "In committee"
    return "Introduced"


def run(args):
    cfg = load_config()
    year = cfg["session_start_year"]
    session = f"{year}-{year + 1}"
    keywords = [k.lower() for k in cfg["keywords"]]

    if args.inspect:
        r = requests.get(DOWNLOADS, timeout=60)
        log(r.status_code)
        for name in sorted(set(re.findall(r'href="([^"]+\.zip)"', r.text, re.I))):
            log(" ", name)
        log(strip_tags(r.text)[:3000])
    zpath = args.zip
    if not zpath:
        zpath = os.path.join(tempfile.gettempdir(), f"pubinfo_{year}.zip")
        if not (args.reuse and os.path.exists(zpath)):
            download(DOWNLOADS + f"pubinfo_{year}.zip", zpath)
    z = zipfile.ZipFile(zpath)
    if args.inspect:
        names = z.namelist()
        log(f"{len(names)} members; first 40:")
        for n in names[:40]:
            log(" ", n, z.getinfo(n).file_size)
        for t in COLS:
            m = member(z, t + ".dat")
            if m:
                head = z.open(m).read(1500).decode("utf-8", "replace")
                log(f"--- {m}\n{head}\n")
            else:
                log(f"--- {t}.dat NOT FOUND")

    tables = {}
    for t in COLS:
        m = member(z, t + ".dat")
        if not m:
            raise SystemExit(f"{t}.dat not found in {zpath}")
        tables[t] = parse_dat(z.read(m), t)
        log(f"{t}: {len(tables[t])} rows")

    session_prefix = f"{year}{year + 1}"
    bills = {b["bill_id"]: b for b in tables["BILL_TBL"] if (b["bill_id"] or "").startswith(session_prefix)}
    versions = {}
    for v in tables["BILL_VERSION_TBL"]:
        if v["bill_id"] in bills:
            versions.setdefault(v["bill_id"], []).append(v)
    authors = {}
    for a in tables["BILL_VERSION_AUTHORS_TBL"]:
        authors.setdefault(a["bill_version_id"], []).append(a)
    history = {}
    for h in tables["BILL_HISTORY_TBL"]:
        if h["bill_id"] in bills:
            history.setdefault(h["bill_id"], []).append(h)

    locs = location_names(z)

    def where(b):
        house = (b.get("current_house") or ("Assembly" if b["measure_type"].startswith("A") else "Senate")).strip()
        sec = (b.get("current_secondary_loc") or b.get("current_location") or "").strip()
        if sec and sec.lower() not in ("desk", "floor"):
            name = locs.get(sec, sec)
            name = re.sub(r"^(Sen|Asm)\.? ", "", name)
            if name.lower() == "rules":
                name = "Rules Committee"
            return f"{house}: {name}"
        return f"{house} {sec.lower()}" if sec else house

    if len(bills) < 10:
        raise SystemExit(f"Only {len(bills)} bills parsed from BILL_TBL; refusing to write (format change?)")

    lob_names = {os.path.basename(n).lower(): n for n in z.namelist() if n.lower().endswith(".lob")}

    def version_xml(v):
        ref = (v.get("bill_xml") or "").strip()
        if not ref:
            return ""
        n = lob_names.get(os.path.basename(ref).lower())
        if n:
            return xml_text(z.read(n))
        if ref.lstrip().startswith("<"):
            return ref
        return ""

    # existing data and commentary define bills we must keep
    data_path = os.path.join(ROOT, "data", "bills.json")
    existing = json.load(open(data_path)) if os.path.exists(data_path) else {"bills": []}
    keep = {b["leg_id"] for b in existing["bills"]}
    sheet_path = os.path.join(ROOT, "tracker.xlsx")
    sheet_rows, _, _ = sheet.read(sheet_path)
    for bid in sheet_rows:
        mt, num = bid.split("-")
        keep.add(f"{session_prefix}0{mt}{num}")

    matched = {}
    for bid, vs in versions.items():
        for v in vs:
            xml = version_xml(v)
            if xml and any(k in strip_tags(xml).lower() for k in keywords):
                matched[bid] = True
                break
    log(f"{len(matched)} bills contain a keyword; {len(keep)} already tracked")

    out = []
    old = {b["leg_id"]: b for b in existing["bills"]}
    for bid in sorted(set(matched) | keep):
        b = bills.get(bid)
        if not b:
            if bid in old:
                out.append(old[bid])
            else:
                log("WARNING: tracked bill not in download:", bid)
            continue
        vs = sorted(versions.get(bid, []), key=lambda v: (iso(v["bill_version_action_date"]), v["version_num"] or ""))
        latest = next((v for v in vs if v["bill_version_id"] == b["latest_bill_version_id"]), vs[-1] if vs else {})
        auth = authors.get(latest.get("bill_version_id"), [])

        def names(kind):
            res = []
            for a in auth:
                if (a.get("contribution") or "").upper() == kind and (a.get("active_flg") or "Y") != "N":
                    h = "(A)" if (a.get("house") or "").upper().startswith("A") else "(S)"
                    res.append(f"{a['name']} {h}")
            return res

        hist = sorted(history.get(bid, []), key=lambda h: (iso(h["action_date"]), int(h.get("action_sequence") or 0)))
        last = hist[-1] if hist else {}
        mt, num = b["measure_type"], b["measure_num"]
        label = bill_label(mt, num)
        xml = version_xml(latest) if latest else ""
        rec = {
            "id": label, "leg_id": bid, "session": session, "measure_type": mt, "number": int(num),
            "house": "Assembly" if mt.startswith("A") else "Senate",
            "authors": names("LEAD_AUTHOR"),
            "principal_coauthors": names("PRINCIPAL_COAUTHOR"),
            "coauthors": names("COAUTHOR"),
            "topic": (latest.get("subject") or "").strip() or (old.get(bid) or {}).get("topic", ""),
            "introduced": iso(vs[0]["bill_version_action_date"]) if vs else "",
            "fiscal_committee": (latest.get("fiscal_committee") or "").upper() == "YES",
            "urgency": (latest.get("urgency") or "").upper() == "YES",
            "vote_required": "2/3" if re.search(r"2/3|two.?thirds", latest.get("vote_required") or "", re.I) else (latest.get("vote_required") or "Majority").title(),
            "stage": stage_of(b, hist),
            "location": where(b),
            "status": (b.get("current_status") or "").strip(),
            "last_action_date": iso(last.get("action_date")),
            "last_action": re.sub(r"\s+", " ", last.get("action") or "").strip(),
            "recent_history": [{"date": iso(h["action_date"]), "action": re.sub(r"\s+", " ", h.get("action") or "").strip()} for h in hist[-5:]][::-1],
            "digest": digest_of(xml) or (old.get(bid) or {}).get("digest", ""),
            "keyword_in_text": bid in matched,
            "links": {k: LEGINFO + f"bill{p}Client.xhtml?bill_id=" + bid for k, p in
                      [("bill", "Nav"), ("text", "Text"), ("status", "Status"), ("history", "History"), ("analysis", "Analysis")]},
            "source": "pubinfo bulk data",
        }
        if not rec["authors"] and bid in old:
            rec["authors"] = old[bid]["authors"]
        out.append(rec)

    out.sort(key=lambda r: (r["measure_type"], r["number"]))
    changed = [{k: v for k, v in r.items() if k != "source"} for r in out] != \
        [{k: v for k, v in r.items() if k != "source"} for r in existing["bills"]]
    updated = dt.date.today().isoformat() if changed else existing.get("updated", dt.date.today().isoformat())
    payload = {"session": session, "updated": updated, "checked": dt.date.today().isoformat(),
               "keyword": ", ".join(cfg["keywords"]), "bills": out}

    if args.dry_run:
        json.dump(payload, sys.stdout, indent=2, ensure_ascii=False)
        return
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
        f.write("\n")

    # bring the spreadsheet's gray columns up to date and add rows for new bills
    def stale(r):
        row = sheet_rows.get(r["id"])
        return (not row or row["topic"] != r["topic"] or row["authors"] != ", ".join(r["authors"]))
    if changed or any(stale(r) for r in out) or args.force_sheet:
        added = sheet.sync_official(sheet_path, out)
        log(f"Updated tracker.xlsx ({len(added)} new rows: {', '.join(added) or 'none'})")
    log(f"Wrote {len(out)} bills")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--inspect", action="store_true", help="print download listing and table headers")
    ap.add_argument("--zip", help="use a local pubinfo zip instead of downloading")
    ap.add_argument("--reuse", action="store_true", help="reuse a previously downloaded zip in the temp dir")
    ap.add_argument("--force-sheet", action="store_true", help="rewrite the spreadsheet's official columns even if nothing changed")
    ap.add_argument("--dry-run", action="store_true", help="print the result instead of writing files")
    run(ap.parse_args())
