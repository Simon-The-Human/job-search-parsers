#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fl.ru RSS: только новые задания + их описания -> md-пачка для агента.

Без argparse — интерфейс run(...) для src/main.py. Дедуп нативный для RSS:
identity = guid (permalink), храним в sqlite seen; уже запрошенное повторно
не выдаётся. Бюджет: скрытая цена (None) проходит всегда, --min-budget
применяется только к известной цене.

Заголовок ровно один — user-agent, как в restclient.http репо. Cookie для
карточек опционально (cookie=... или env FLRU_COOKIE); гостю карточка может 403.
Описание берётся только из div.fl-project-content__description-text.
"""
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


def run(url="https://www.fl.ru/rss/?category=5", out=None, jsonl=None,
        db="../youdo-data/flru_seen.sqlite", cookie=None, no_fetch=False,
        fetch_all=False, min_budget=1500, keep=None, sleep=1.0):
    """Интерфейс для src/main.py: новые задания fl.ru + описания -> md/jsonl."""
    cookie = cookie or os.environ.get("FLRU_COOKIE")
    seen_db = open_seen(db)
    known = set() if fetch_all else {r[0] for r in seen_db.execute("SELECT guid FROM seen")}
    items = parse(fetch(url))
    rx = re.compile(keep, re.I) if keep else None
    rows = [i for i in items
            if (i["budget"] is None or i["budget"] >= min_budget)
            and (rx is None or rx.search(i["title"]))
            and (fetch_all or i["guid"] not in known)]

    md = ["# fl.ru новые задания (%s)" % time.strftime("%Y-%m-%d %H:%M"), ""]
    for i in rows:
        desc = ""
        if not no_fetch:
            try:
                desc = description(fetch(i["url"], cookie))
            except Exception as exc:  # noqa: BLE001
                desc = "(карточка недоступна: %s)" % exc
            time.sleep(sleep)
        i["description"] = desc
        md += ["## %s" % i["title"],
               "- url: %s" % i["url"],
               "- budget: %s | published: %s" % (
                   i["budget"] if i["budget"] is not None else "скрыт", i["published"]),
               "", desc or "(описание не запрошено)", ""]
        seen_db.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?)",
                        (i["guid"], i["url"], i["published"],
                         time.strftime("%Y-%m-%dT%H:%M:%S")))
        seen_db.commit()
        print("%s | %s | %s" % (i["budget"], i["title"], i["url"]))
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        open(out, "w", encoding="utf-8").write("\n".join(md) + "\n")
    if jsonl:
        os.makedirs(os.path.dirname(jsonl) or ".", exist_ok=True)
        with open(jsonl, "w", encoding="utf-8") as fh:
            for i in rows:
                fh.write(json.dumps(i, ensure_ascii=False) + "\n")
    print("feed: %d -> new: %d (seen db: %s)" % (len(items), len(rows), db),
          file=sys.stderr)
    return rows
