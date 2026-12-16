#!/usr/bin/env python3
"""Download tracker.xlsx from a OneDrive "anyone with the link" share.

The share link is read from the ONEDRIVE_URL environment variable (set as a
GitHub Actions secret), so it never appears in the repository or the logs.

Usage: ONEDRIVE_URL=... python scripts/fetch_sheet.py [output_path]
"""
import base64
import io
import os
import re
import sys
import urllib.parse
import zipfile

import requests

UA = {"User-Agent": "Mozilla/5.0 (ca-ai-bill-tracker)"}


def is_xlsx(data):
    if not data.startswith(b"PK"):
        return False
    try:
        return "xl/workbook.xml" in zipfile.ZipFile(io.BytesIO(data)).namelist()
    except zipfile.BadZipFile:
        return False


def add_param(url, key, val):
    p = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qsl(p.query, keep_blank_values=True)
    q = [(k, v) for k, v in q if k != key] + [(key, val)]
    return urllib.parse.urlunsplit(p._replace(query=urllib.parse.urlencode(q)))


def candidates(share):
    token = "u!" + base64.urlsafe_b64encode(share.encode()).decode().rstrip("=")
    yield "shares API", f"https://api.onedrive.com/v1.0/shares/{token}/root/content"
    yield "share link + download=1", add_param(share, "download", "1")
    try:
        r = requests.get(share, headers=UA, timeout=60, allow_redirects=True)
        final = r.url
    except requests.RequestException:
        return
    yield "resolved link + download=1", add_param(final, "download", "1")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(final).query))
    resid = q.get("resid") or q.get("id")
    auth = q.get("authkey") or q.get("e")
    if resid:
        cid = q.get("cid") or resid.split("!")[0]
        u = f"https://onedrive.live.com/download?cid={cid}&resid={urllib.parse.quote(resid)}"
        yield "download endpoint", u + (f"&authkey={urllib.parse.quote(auth)}" if auth else "")
    m = re.search(r'"(https://[^"]+?download[^"]*?)"', r.text or "")
    if m:
        yield "download link in page", m.group(1).encode().decode("unicode_escape")


def main():
    share = os.environ.get("ONEDRIVE_URL", "").strip()
    out = sys.argv[1] if len(sys.argv) > 1 else "tracker.xlsx"
    if not share:
        sys.exit("ONEDRIVE_URL is not set. Add it under Settings > Secrets and variables > Actions.")
    for name, url in candidates(share):
        try:
            r = requests.get(url, headers=UA, timeout=120, allow_redirects=True)
        except requests.RequestException as e:
            print(f"  {name}: {type(e).__name__}", file=sys.stderr)
            continue
        if r.ok and is_xlsx(r.content):
            open(out, "wb").write(r.content)
            print(f"Downloaded spreadsheet from OneDrive ({len(r.content):,} bytes, via {name})", file=sys.stderr)
            return
        print(f"  {name}: HTTP {r.status_code}, {r.headers.get('content-type', '?')}, not a workbook", file=sys.stderr)
    sys.exit("Could not download the spreadsheet from OneDrive. Check that the link is set to 'Anyone with the link can view'.")


if __name__ == "__main__":
    main()
