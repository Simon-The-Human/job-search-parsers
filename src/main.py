#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Единая точка входа парсеров. argparse живёт ТОЛЬКО здесь.

Остальные модули (youdo/parse_youdo, youdo/fetch_youdo, youdo/youdo_pipeline,
avito/parse_avito, flru/rss_fetch) — без argparse, только функции run(...),
которые main вызывает напрямую.

    nix run . -- daily --session src/youdo/youdo_session.json --out-root ../youdo-data
    nix run . -- youdo --session src/youdo/youdo_session.json --pages 3 --subs all --out ../youdo-data
    nix run . -- youdo --map-subs --out ../youdo-data
    nix run . -- flru --out ../youdo-data/flru.md
    nix run . -- avito listing.html -o out.md
    nix run . -- triage youdo/raw/*.json --csv sweep.csv --md sweep.md
    nix run . -- fetch --session src/youdo/youdo_session.json --out youdo/raw

Бюджет: задачи без назначенной цены (скрытый бюджет) НЕ отбрасываются —
пол --floor/--min-budget применяется только к известной цене.
"""
import argparse
import importlib.util
import os
import sys
import time

SRC = os.path.dirname(os.path.abspath(__file__))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SRC, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_parser():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("youdo", help="конвейер: список -> карточки -> index/sqlite")
    p.add_argument("--session", default=os.path.join(SRC, "youdo", "youdo_session.json"))
    p.add_argument("--out", default="../youdo-data")
    p.add_argument("--pages", type=int, default=3)
    p.add_argument("--subs", default="all")
    p.add_argument("--virtual", default="true", choices=["true", "false"])
    p.add_argument("--chunk-size", type=int, default=100)
    p.add_argument("--sleep", type=float, default=1.0)
    p.add_argument("--max-tasks", type=int, default=0)
    p.add_argument("--rescan", action="store_true")
    p.add_argument("--parse-only", default=None, metavar="DIR")
    p.add_argument("--map-subs", action="store_true")
    p.add_argument("--floor", type=int, default=1500)

    p = sub.add_parser("flru", help="fl.ru RSS: только новые + описания -> md")
    p.add_argument("--url", default="https://www.fl.ru/rss/?category=5")
    p.add_argument("--out", default=None, help="md-пачка; без него строки в stdout")
    p.add_argument("--jsonl", default=None)
    p.add_argument("--db", default="../youdo-data/flru_seen.sqlite")
    p.add_argument("--cookie", default=os.environ.get("FLRU_COOKIE"))
    p.add_argument("--no-fetch", action="store_true", help="не ходить в карточки")
    p.add_argument("--all", action="store_true", help="игнорировать seen-дедуп")
    p.add_argument("--min-budget", type=int, default=1500)
    p.add_argument("--keep", default=None, help="regex по заголовку")
    p.add_argument("--sleep", type=float, default=1.0)

    p = sub.add_parser("avito", help="разбор одного сохранённого объявления Авито")
    p.add_argument("file")
    p.add_argument("-o", "--md", default="avito-listing.md")
    p.add_argument("--json", default="")

    p = sub.add_parser("triage", help="офлайн-триаж сохранённых ответов YouDo")
    p.add_argument("files", nargs="+")
    p.add_argument("--csv", default=None)
    p.add_argument("--md", default=None)
    p.add_argument("--floor", type=int, default=1500)

    p = sub.add_parser("fetch", help="сбор ленты YouDo по sub (POST на своей машине)")
    p.add_argument("--session", required=True)
    p.add_argument("--out", default="youdo/raw")
    p.add_argument("--subs", default="all")
    p.add_argument("--virtual", default="true", choices=["true", "false"])
    p.add_argument("--sleep", type=float, default=1.0)

    p = sub.add_parser("daily", help="fl.ru + YouDo за день в один каталог-пачку")
    p.add_argument("--session", default=os.path.join(SRC, "youdo", "youdo_session.json"))
    p.add_argument("--out-root", default="../youdo-data")
    p.add_argument("--pages", type=int, default=3)
    p.add_argument("--subs", default="all")
    p.add_argument("--virtual", default="true", choices=["true", "false"])
    p.add_argument("--sleep", type=float, default=1.0)
    p.add_argument("--min-budget", type=int, default=1500)
    p.add_argument("--no-fetch", action="store_true")
    return ap


def main():
    a = build_parser().parse_args()
    if a.cmd == "youdo":
        load("youdo_pipeline", "youdo/youdo_pipeline.py").run(
            session=a.session, out=a.out, pages=a.pages, subs=a.subs, virtual=a.virtual,
            chunk_size=a.chunk_size, sleep=a.sleep, max_tasks=a.max_tasks,
            rescan=a.rescan, parse_only=a.parse_only, map_subs=a.map_subs, floor=a.floor)
    elif a.cmd == "flru":
        load("flru_rss", "flru/rss_fetch.py").run(
            url=a.url, out=a.out, jsonl=a.jsonl, db=a.db, cookie=a.cookie,
            no_fetch=a.no_fetch, fetch_all=a.all, min_budget=a.min_budget,
            keep=a.keep, sleep=a.sleep)
    elif a.cmd == "avito":
        load("parse_avito", "avito/parse_avito.py").run(
            file=a.file, md=a.md, json_out=a.json)
    elif a.cmd == "triage":
        load("parse_youdo", "youdo/parse_youdo.py").run(
            files=a.files, csv_out=a.csv, md=a.md, floor=a.floor)
    elif a.cmd == "fetch":
        load("fetch_youdo", "youdo/fetch_youdo.py").run(
            session=a.session, out=a.out, subs=a.subs, virtual=a.virtual, sleep=a.sleep)
    elif a.cmd == "daily":
        d = os.path.join(a.out_root, "daily-" + time.strftime("%Y-%m-%d"))
        os.makedirs(d, exist_ok=True)
        load("flru_rss", "flru/rss_fetch.py").run(
            out=os.path.join(d, "flru.md"),
            db=os.path.join(a.out_root, "flru_seen.sqlite"),
            min_budget=a.min_budget, no_fetch=a.no_fetch, sleep=a.sleep)
        load("youdo_pipeline", "youdo/youdo_pipeline.py").run(
            session=a.session, out=os.path.join(d, "youdo"), pages=a.pages,
            subs=a.subs, virtual=a.virtual, sleep=a.sleep, floor=a.min_budget)
        print("bundle: %s  (flru.md + youdo/index.jsonl)" % d, file=sys.stderr)


if __name__ == "__main__":
    main()
