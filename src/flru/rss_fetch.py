#!/usr/bin/env python3
"""fl.ru RSS: только новые задания + их описания -> md-пачка для агента.

Дедуп нативный для RSS: identity = guid (permalink), храним в sqlite seen;
то, что уже запрашивал, повторно не выдаётся и не шлётся агенту.

    nix run .#flru-rss -- --out ../youdo-data/daily-2026-12-20/flru.md
    nix run .#flru-rss -- --no-fetch --min-budget 1500 --keep 'python|бот|парс'

Заголовок ровно один — user-agent, как в restclient.http репо. Cookie для
карточек опционально: --cookie или env FLRU_COOKIE (карточки гостю могут 403).
Описание берётся только из div.fl-project-content__description-text.
"""
import argparse
import html as html_mod
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/148.0.0.0 Safari/537.36")
BUDGET = re.compile(r"Бюджет:\s*([\d\s]+)\s*₽")
DESC_OPEN = re.compile(r'<div[^>]*class="[^"]*fl-project-content__description-text[^"]*"[^>]*>')
TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")


def fetch(url, cookie=None):
    headers = {"user-agent": UA}
    if cookie:
        headers["cookie"] = cookie
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def parse(raw):
    root = ET.fromstring(raw)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        m = BUDGET.search(title)
        items.append({
            "guid": (it.findtext("guid") or link).strip(),
            "title": title,
            "url": link,
            "published": (it.findtext("pubDate") or "").strip(),
            "budget": int(m.group(1).replace(" ", "")) if m else None,
        })
    return items


def description(page):
    """Только текст описания задания, без обвязки страницы."""
    m = DESC_OPEN.search(page)
    if not m:
        return ""
    start = m.end()
    depth = 1
    end = len(page)
    for t in re.finditer(r"<div\b|</div>", page[start:]):
        depth += 1 if t.group(0) == "<div" else -1
        if depth == 0:
            end = start + t.start()
            break
    txt = html_mod.unescape(TAG.sub(" ", page[start:end]))
    return WS.sub(" ", txt).strip()


def open_seen(path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS seen(guid TEXT PRIMARY KEY, url TEXT, "
               "published TEXT, first_seen TEXT)")
    db.commit()
    return db


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="https://www.fl.ru/rss/?category=5")
    ap.add_argument("--out", default=None, help="md-пачка; без него строки в stdout")
    ap.add_argument("--jsonl", default=None)
    ap.add_argument("--db", default="flru_seen.sqlite")
    ap.add_argument("--cookie", default=os.environ.get("FLRU_COOKIE"))
    ap.add_argument("--no-fetch", action="store_true", help="не ходить в карточки")
    ap.add_argument("--all", action="store_true", help="игнорировать seen-дедуп")
    ap.add_argument("--min-budget", type=int, default=0)
    ap.add_argument("--keep", default=None, help="regex по заголовку")
    ap.add_argument("--sleep", type=float, default=1.0)
    args = ap.parse_args()

    db = open_seen(args.db)
    known = {r[0] for r in db.execute("SELECT guid FROM seen")} if not args.all else set()
    items = parse(fetch(args.url))
    rx = re.compile(args.keep, re.I) if args.keep else None
    rows = [i for i in items
            if (i["budget"] is None or i["budget"] >= args.min_budget)
            and (rx is None or rx.search(i["title"]))
            and (args.all or i["guid"] not in known)]

    md = ["# fl.ru новые задания (%s)" % time.strftime("%Y-%m-%d %H:%M"), ""]
    for n, i in enumerate(rows, 1):
        desc = ""
        if not args.no_fetch:
            try:
                desc = description(fetch(i["url"], args.cookie))
            except Exception as exc:  # noqa: BLE001
                desc = "(карточка недоступна: %s)" % exc
            time.sleep(args.sleep)
        i["description"] = desc
        md += ["## %s" % i["title"],
               "- url: %s" % i["url"],
               "- budget: %s | published: %s" % (i["budget"], i["published"]),
               "", desc or "(описание не запрошено)", ""]
        db.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?)",
                   (i["guid"], i["url"], i["published"], time.strftime("%Y-%m-%dT%H:%M:%S")))
        db.commit()
        print("%s | %s | %s" % (i["budget"], i["title"], i["url"]))
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        open(args.out, "w", encoding="utf-8").write("\n".join(md) + "\n")
    if args.jsonl:
        os.makedirs(os.path.dirname(args.jsonl) or ".", exist_ok=True)
        with open(args.jsonl, "w", encoding="utf-8") as fh:
            for i in rows:
                fh.write(json.dumps(i, ensure_ascii=False) + "\n")
    print("feed: %d -> new: %d (seen db: %s)" % (len(items), len(rows), args.db),
          file=sys.stderr)


if __name__ == "__main__":
    main()
