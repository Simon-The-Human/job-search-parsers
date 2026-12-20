#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Офлайн-парсер сохранённых ответов YouDo API (youdo/raw/sub_<id>.json).

    python3 scripts/parse_youdo.py youdo/raw/*.json -o youdo/youdo-sweep.csv --md youdo/youdo-sweep.md

Извлекает ResultObject.Items[i]: Url, заголовок, цену, sub, предложения, virtual.
Фильтр: IT/системы удалённо; серый список (накрутка/спам/обзвон/регистрации/
CAPTCHA/SMS-фермы/визовые боты); people-роли; бюджет ниже пола.
Группирует по sub и даёт вердикт keep/drop по числу прошедших фильтр задач.
Только stdlib.
"""
import argparse
import csv
import glob
import json
import os
import re
import sys

GREY = re.compile(
    r"накрутк|просмотр|лайк|подписчик|рассылк|спам|обзвон|прозвон|холодн|"
    r"captcha|каптч|sms|смс|активац|регистрац|аккаунт|визов|слот|парсинг клиент|"
    r"лиды|лидоген|поиск клиент|привлечен клиент|зарегистрироваться на сайте|"
    r"регистрация на сайте|за рекомендаци|найти учеников|нужны клиенты|нужны заявки", re.I)
PEOPLE = re.compile(
    r"нян|сиделк|компаньон|уборк|курьер|доставк|грузчик|перевез|водител|"
    r"маникюр|педикюр|стрижк|массаж|косметолог|тату|няня|репетитор|нян|"
    r"помощник по хозяйств|личный помощник|копирайтинг|переводчик|smm|"
    r"презентац|расшифровк|обзвон|звонок|звонoк|звoнок|консультаци|интервью|"
    r"опрос|исследовани|приходящ|подбор персонал|репутаци|отзыв на|арбитраж|"
    r"яндекс директ|упаковка профиля|маск|учебная работа|помощник|ассистент", re.I)
IT = re.compile(
    r"linux|сервер|vps|деплой|deploy|docker|контейнер|мониторинг|бэкап|backup|"
    r"ci/cd|gitlab|ansible|nginx|postgres|mysql|база данных|\bбд\b|скрипт|\bбот\b|telegram|"
    r"парсер|парсинг|python|bash|shell|openwrt|сети|network|wi-fi|wifi|маршрутиз|"
    r"\bssl\b|домен|\bdns\b|\bapi\b|интеграц|автоматизац|администрирован|настройк сервер|"
    r"восстановлен данных|вирус", re.I)
SITE = re.compile(r"сайт|лендинг|верстк|визитк|wordpress|joomla|битрикс|tilda|магазин под ключ", re.I)
VAGUE = re.compile(r"удаленная работа|удалённая подработка|удаленная подработка|простое задание|несложное задание|найти подработку|подработка на каждый день", re.I)
FLOOR = 1500


def pick(item, keys, default=None):
    for k in keys:
        if k in item and item[k] not in (None, ""):
            return item[k]
    return default


def verdict_of(text, price, floor=FLOOR):
    """Машиный триаж: grey/people/site/vague/off-profile/below-floor/KEEP."""
    if GREY.search(text):
        return "grey"
    if PEOPLE.search(text):
        return "people"
    if SITE.search(text):
        return "off-profile-site"
    if VAGUE.search(text):
        return "vague-card"
    if not IT.search(text):
        return "off-profile"
    if price is not None and price < floor:
        return "below-floor"
    return "KEEP"


def price_of(item):
    v = pick(item, ["PriceAmount", "Price", "PriceMax", "Budget", "PriceTo", "Cost"], None)
    if isinstance(v, dict):
        v = v.get("Max") or v.get("Value") or v.get("Amount")
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", "--csv", default=None)
    ap.add_argument("--md", default=None)
    ap.add_argument("--floor", type=int, default=FLOOR)
    args = ap.parse_args()

    paths = []
    for pat in args.files:
        paths.extend(sorted(glob.glob(pat)))
    rows = []
    per_sub = {}
    for path in paths:
        m = re.search(r"sub_(\d+)", os.path.basename(path))
        sid = int(m.group(1)) if m else None
        try:
            raw = open(path, encoding="utf-8").read()
            obj, _ = json.JSONDecoder().raw_decode(raw)  # restclient дописывает хвост
        except Exception as exc:  # noqa: BLE001
            print("skip %s: %s" % (path, exc))
            continue
        items = (obj.get("ResultObject") or {}).get("Items") or []
        kept = 0
        for it in items:
            title = pick(it, ["Title", "Name", "Subject", "Description"], "") or ""
            url = pick(it, ["Url", "URL", "Link"], "") or ""
            if url and not str(url).startswith("http"):
                url = "https://youdo.com" + str(url)
            price = price_of(it)
            if price == 0:
                price = None  # list-endpoint отдаёт 0, цена только в карточке
            sub = pick(it, ["SubCategoryId", "SubCategory", "CategoryId"], None) or pick(it, ["CategoryFlag"], sid)
            offers = pick(it, ["OffersCount", "Offers", "ResponsesCount"], None)
            virtual = pick(it, ["IsVirtual", "Virtual", "CanBeRemote"], None)
            text = str(title)
            verdict = verdict_of(text, price, args.floor)
            if verdict == "KEEP":
                kept += 1
            rows.append({"sub": sub, "verdict": verdict, "price": price,
                         "offers": offers, "virtual": virtual,
                         "title": text[:120], "url": url})
        per_sub[sid] = {"total": len(items), "kept": kept}

    if args.csv:
        os.makedirs(os.path.dirname(args.csv) or ".", exist_ok=True)
        with open(args.csv, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["sub", "verdict", "price", "offers",
                                               "virtual", "title", "url"])
            w.writeheader()
            w.writerows(rows)
    lines = ["# YouDo sweep per sub", "",
             "| sub | всего | прошло фильтр | вердикт |", "|---|---|---|---|"]
    for sid, st in sorted(per_sub.items(), key=lambda kv: (kv[0] is None, kv[0])):
        verdict = "keep" if st["kept"] > 0 else "drop"
        lines.append("| %s | %d | %d | %s |" % (sid, st["total"], st["kept"], verdict))
    lines += ["", "## KEEP задачи"]
    for r in rows:
        if r["verdict"] == "KEEP":
            lines.append("- [%s](%s) sub=%s price=%s offers=%s" %
                         (r["title"], r["url"], r["sub"], r["price"], r["offers"]))
    out = "\n".join(lines) + "\n"
    if args.md:
        os.makedirs(os.path.dirname(args.md) or ".", exist_ok=True)
        open(args.md, "w", encoding="utf-8").write(out)
    print(out)
    print("rows:", len(rows), "| subs:", len(per_sub))


if __name__ == "__main__":
    main()
