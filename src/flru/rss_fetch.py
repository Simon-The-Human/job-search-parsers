#!/usr/bin/env python3
"""fl.ru RSS -> JSONL/CSV для триажа. Древние технологии: нативный RSS без парсера.

    nix run .#flru-rss -- --out ../youdo-data/flru.jsonl
    nix run .#flru-rss -- --min-budget 1500 --keep 'python|бот|скрипт|linux|сервер'

Только stdlib (urllib + xml.etree). Лента: https://www.fl.ru/rss/?category=5
(Программирование; проверена живой). Заголовок ровно один — user-agent, как в
restclient.http репо; другого не надо.
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/148.0.0.0 Safari/537.36")
BUDGET = re.compile(r"Бюджет:\s*([\d\s]+)\s*₽")


def fetch(url):
    req = urllib.request.Request(url, headers={"user-agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def parse(raw):
    root = ET.fromstring(raw)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        m = BUDGET.search(title)
        items.append({
            "title": title,
            "url": (it.findtext("link") or "").strip(),
            "published": (it.findtext("pubDate") or "").strip(),
            "budget": int(m.group(1).replace(" ", "")) if m else None,
        })
    return items


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="https://www.fl.ru/rss/?category=5")
    ap.add_argument("--out", default=None, help="JSONL путь; без него печать в stdout")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--min-budget", type=int, default=0)
    ap.add_argument("--keep", default=None, help="regex по заголовку; без него все")
    args = ap.parse_args()

    items = parse(fetch(args.url))
    rx = re.compile(args.keep, re.I) if args.keep else None
    rows = [i for i in items
            if (i["budget"] is None or i["budget"] >= args.min_budget)
            and (rx is None or rx.search(i["title"]))]
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            for i in rows:
                fh.write(json.dumps(i, ensure_ascii=False) + "\n")
    if args.csv:
        os.makedirs(os.path.dirname(args.csv) or ".", exist_ok=True)
        with open(args.csv, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["title", "url", "published", "budget"])
            w.writeheader()
            w.writerows(rows)
    for i in rows:
        print("%s | %s | %s" % (i["budget"], i["title"], i["url"]))
    print("items: %d -> kept: %d" % (len(items), len(rows)), file=sys.stderr)


if __name__ == "__main__":
    main()
