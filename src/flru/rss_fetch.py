#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fl.ru RSS: новые задания в окне all/3-days/today + описания -> md/jsonl.

Чистый функциональный стиль, без БД. Состояние — append-only flat files в
data/flru (gitignored): seen.jsonl (дедуп по guid) и прогоны
flru-<date>-<window>/flru.md|jsonl. md ДОПИСЫВАЕТСЯ, не зануляется.

Интерфейс run(...) для src/main.py. Заголовок один — user-agent (restclient.http).
Cookie опционально (cookie= / FLRU_COOKIE); гостю карточка может 403. Описание
только из div.fl-project-content__description-text. Скрытый бюджет проходит.
"""
import html as html_mod
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/148.0.0.0 Safari/537.36")
BUDGET = re.compile(r"Бюджет:\s*([\d\s]+)\s*₽")
DESC_OPEN = re.compile(r'<div[^>]*class="[^"]*fl-project-content__description-text[^"]*"[^>]*>')
TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
WINDOWS = ("all", "3-days", "today")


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


def item_time(item):
    try:
        return parsedate_to_datetime(item["published"])
    except (TypeError, ValueError):
        return None


def in_window(item, window, now):
    """all — всё; today — сегодня (локально); 3-days — последние 72 часа."""
    if window == "all":
        return True
    dt = item_time(item)
    if dt is None:
        return True  # без даты не отбрасываем
    if window == "today":
        return dt.astimezone().date() == now.astimezone().date()
    if window == "3-days":
        return 0 <= (now - dt).total_seconds() <= 3 * 86400
    return True


def read_seen(path):
    if not os.path.exists(path):
        return set()
    seen = set()
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                seen.add(json.loads(line)["guid"])
            except (ValueError, KeyError):
                continue
    return seen


def select(items, window, now, seen, fetch_all, min_budget, keep):
    rx = re.compile(keep, re.I) if keep else None
    out = []
    for i in items:
        if not in_window(i, window, now):
            continue
        if i["budget"] is not None and i["budget"] < min_budget:
            continue
        if rx and not rx.search(i["title"]):
            continue
        if not fetch_all and i["guid"] in seen:
            continue
        out.append(i)
    return out


def run(url="https://www.fl.ru/rss/?category=5", window="all",
        data_dir="data/flru", cookie=None, no_fetch=False, fetch_all=False,
        min_budget=1500, keep=None, sleep=1.0):
    """Интерфейс для src/main.py. Возвращает новые записи; пишет flat files."""
    if window not in WINDOWS:
        raise ValueError("window должен быть один из %s" % (WINDOWS,))
    cookie = cookie or os.environ.get("FLRU_COOKIE")
    now = datetime.now(timezone.utc)
    os.makedirs(data_dir, exist_ok=True)
    seen_path = os.path.join(data_dir, "seen.jsonl")
    seen = set() if fetch_all else read_seen(seen_path)
    items = parse(fetch(url))
    rows = select(items, window, now, seen, fetch_all, min_budget, keep)

    run_dir = os.path.join(data_dir, "flru-%s-%s" % (now.astimezone().strftime("%Y-%m-%d"), window))
    os.makedirs(run_dir, exist_ok=True)
    md_path = os.path.join(run_dir, "flru.md")
    jsonl_path = os.path.join(run_dir, "flru.jsonl")

    md = ["", "# fl.ru новые задания (%s, window=%s)" % (time.strftime("%Y-%m-%d %H:%M"), window), ""]
    with open(jsonl_path, "a", encoding="utf-8") as jf, open(seen_path, "a", encoding="utf-8") as sf:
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
            jf.write(json.dumps(i, ensure_ascii=False) + "\n")
            sf.write(json.dumps({"guid": i["guid"], "url": i["url"],
                                 "published": i["published"],
                                 "first_seen": time.strftime("%Y-%m-%dT%H:%M:%S")},
                                ensure_ascii=False) + "\n")
            print("%s | %s | %s" % (i["budget"], i["title"], i["url"]))
    with open(md_path, "a", encoding="utf-8") as mf:
        mf.write("\n".join(md) + "\n")
    print("feed: %d -> new: %d | window=%s | run: %s" % (len(items), len(rows), window, run_dir),
          file=sys.stderr)
    return rows
