#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Единая точка входа парсеров. argparse живёт ТОЛЬКО здесь.

Остальные модули — без argparse и без БД, только функции run(...) в чистом
функциональном стиле; состояние — append-only flat files в data/ (gitignored).

    nix run . -- daily --session src/youdo/youdo_session.json
    nix run . -- flru --window today
    nix run . -- flru --window 3-days --keep 'python|бот|парс'
    nix run . -- flru --window all --all
    nix run . -- youdo --session src/youdo/youdo_session.json --pages 3 --subs all
    nix run . -- youdo --map-subs
    nix run . -- avito listing.html -o out.md
    nix run . -- triage youdo/raw/*.json --csv sweep.csv --md sweep.md

flru: окно all/3-days/today; прогон пишется в data/flru/flru-<date>-<window>/
(flru.md дописывается, не зануляется); дедуп по guid в data/flru/seen.jsonl.
Бюджет: скрытая цена проходит всегда, пол давит только известную цену.
"""
import argparse
import importlib.util
import os
import sys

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

    p = sub.add_parser("youdo", help="конвейер: список -> карточки -> index.jsonl")
    p.add_argument("--session", default=os.path.join(SRC, "youdo", "youdo_session.json"))
    p.add_argument("--out", default="data/youdo")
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

    p = sub.add_parser("flru", help="fl.ru RSS: новые в окне all/3-days/today -> md")
    p.add_argument("--url", default="https://www.fl.ru/rss/?category=5")
    p.add_argument("--window", default="all", choices=["all", "3-days", "today"])
    p.add_argument("--data-dir", default="data/flru")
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

    p = sub.add_parser("daily", help="fl.ru + YouDo за прогон в data/")
    p.add_argument("--session", default=os.path.join(SRC, "youdo", "youdo_session.json"))
    p.add_argument("--data-root", default="data")
    p.add_argument("--window", default="all", choices=["all", "3-days", "today"])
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
            url=a.url, window=a.window, data_dir=a.data_dir, cookie=a.cookie,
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
        flru_dir = os.path.join(a.data_root, "flru")
        youdo_out = os.path.join(a.data_root, "youdo")
        load("flru_rss", "flru/rss_fetch.py").run(
            window=a.window, data_dir=flru_dir, min_budget=a.min_budget,
            no_fetch=a.no_fetch, sleep=a.sleep)
        load("youdo_pipeline", "youdo/youdo_pipeline.py").run(
            session=a.session, out=youdo_out, pages=a.pages, subs=a.subs,
            virtual=a.virtual, sleep=a.sleep, floor=a.min_budget)
        print("flru: %s/flru-<date>-%s/flru.md | youdo: %s/index.jsonl" %
              (flru_dir, a.window, youdo_out), file=sys.stderr)


if __name__ == "__main__":
    main()
