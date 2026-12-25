#!/usr/bin/env python3
"""Uptime check for The Unsorted Life link page.

Fetches the live GitHub Pages address, confirms it returns 200 and that its
<title> contains "The Unsorted Life". If the first try fails it waits and
tries once more before calling the page down. Also notes whether the old
capitalized address (/UnsortedLife/) still 404s.

Exit code 0 means up, 1 means down. Writes a short report to stdout and,
when running in GitHub Actions, to $GITHUB_STEP_SUMMARY and $GITHUB_OUTPUT.

Run it locally with: python3 check_uptime.py
"""
import os
import re
import sys
import time
import urllib.error
import urllib.request

LIVE_URL = "https://jseipos.github.io/unsortedlife/"
OLD_URL = "https://jseipos.github.io/UnsortedLife/"
TITLE_MUST_CONTAIN = "The Unsorted Life"
RETRY_WAIT_SECONDS = int(os.environ.get("RETRY_WAIT_SECONDS", "120"))


def fetch(url):
    """Return (status, title, error) for url. status is None on network error."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "unsortedlife-uptime-check", "Cache-Control": "no-cache"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read(200_000).decode("utf-8", errors="replace")
            m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
            title = m.group(1).strip() if m else ""
            return resp.status, title, ""
    except urllib.error.HTTPError as e:
        return e.code, "", f"HTTP {e.code}"
    except Exception as e:  # DNS, timeout, TLS and so on
        return None, "", f"{type(e).__name__}: {e}"


def is_up(status, title):
    return status == 200 and TITLE_MUST_CONTAIN.lower() in title.lower()


def describe(status, title, error):
    if status is None:
        return f"no response ({error})"
    if status != 200:
        return f"HTTP {status}"
    if not title:
        return "HTTP 200 but no <title> found"
    return f'HTTP 200, title "{title}"'


def main():
    status, title, error = fetch(LIVE_URL)
    first = describe(status, title, error)
    tries = 1
    if not is_up(status, title):
        print(f"First try failed: {first}. Retrying in {RETRY_WAIT_SECONDS}s.")
        time.sleep(RETRY_WAIT_SECONDS)
        status, title, error = fetch(LIVE_URL)
        tries = 2
    up = is_up(status, title)
    live = describe(status, title, error)

    old_status, old_title, old_error = fetch(OLD_URL)
    if old_status == 404:
        old = "still 404 (expected since the repo rename)"
    elif is_up(old_status, old_title):
        old = "now works"
    else:
        old = describe(old_status, old_title, old_error)

    if up:
        report = f"UP: {LIVE_URL} returned {live}. Old capitalized address: {old}."
    else:
        report = (
            f"DOWN: {LIVE_URL} failed {tries} times. First try: {first}. "
            f"Last try: {live}. Old capitalized address: {old}.\n\n"
            "Likely fixes in GitHub: Settings, Pages, source set to Deploy from a branch, "
            "main, / (root). Also check that the repo was not renamed or made private and "
            "that index.html is still at the repo root."
        )
    print(report)

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(report + "\n")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"up={'true' if up else 'false'}\n")
            f.write("report<<EOF\n" + report + "\nEOF\n")
    return 0 if up else 1


if __name__ == "__main__":
    sys.exit(main())
