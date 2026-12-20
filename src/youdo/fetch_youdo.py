#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Локальный сборщик ленты YouDo по подкатегориям (sub).

Запускать НА СВОЕЙ машине (здесь есть сеть и cookies браузера):
    python3 scripts/fetch_youdo.py --session scripts/youdo_session.json --out youdo/raw

--session: JSON {"cookie": "<строка cookie из devtools>", "headers": {<доп. заголовки>}}
Заголовки по умолчанию имитируют браузерный XHR (origin/referer/x-requested-with).
Для каждого sub делает POST https://youdo.com/api/tasks/tasks/ ; если с
searchRequestId ответ пустой/ошибка - повторяет без него.
Сохраняет youdo/raw/sub_<id>.json и печатает число Items.
Только stdlib (urllib), pip не нужен.
"""
import argparse
import json
import os
import sys
import time
import urllib.request

URL = "https://youdo.com/api/tasks/tasks/"

# podkategorii treh nazvannyh kategorij (30 id, porjadok kak v dereve stranicy)
SUBS_VIRTUAL = [248, 130, 39, 247, 37, 131, 40, 249, 64, 38, 250, 107]
SUBS_COMPUTER = [30, 34, 32, 110, 84, 31, 87, 109, 90]
SUBS_DEV = [148, 146, 62, 63, 244, 245, 147, 246, 108]
ALL_SUBS = SUBS_VIRTUAL + SUBS_COMPUTER + SUBS_DEV

BASE_BODY = {
    "q": "",
    "list": "all",
    "status": "opened",
    "radius": 50,
    "lat": 55.755864,
    "lng": 37.617698,
    "page": 1,
    "noOffers": False,
    "onlySbr": False,
    "onlyB2B": False,
    "onlyVacancies": False,
    "priceMin": "",
    "sortType": 1,
    "onlyVirtual": True,
    "sub": [],
    "searchRequestId": "dea4c09f-e97c-851e-cb98-5b0cc6932981",
}


def post(body, cookie, extra_headers, url=URL, hops=0, token=None):
    data = json.dumps(body).encode("utf-8")
    headers = {
        "accept": "application/json, text/plain, */*",
        "accept-language": "ru,en-US;q=0.9,en;q=0.8,sv;q=0.7",
        "content-type": "application/json; charset=utf-8",
        "origin": "https://youdo.com",
        "referer": "https://youdo.com/tasks-all-opened-all",
        "user-agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"),
        "x-requested-with": "XMLHttpRequest",
        "x-featuresetid": "1271",
        "sec-ch-ua": '"Chromium";v="148", "Google Chrome";v="148", "Not/A)Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Linux"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "priority": "u=1, i",
        "cookie": cookie,
    }
    if token:
        headers["authorization"] = "Bearer " + token
    headers.update(extra_headers or {})
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            ctype = resp.headers.get("content-type", "")
            raw = resp.read().decode("utf-8")
            if "json" not in ctype:
                raise RuntimeError("non-JSON response (content-type=%s): "
                                   "вероятно страница login/редиректа" % ctype)
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        if exc.code in (301, 302, 303, 307, 308) and hops < 4:
            loc = exc.headers.get("Location")
            if not loc:
                raise
            newurl = urllib.parse.urljoin(url, loc)
            if "login" in newurl or "auth" in newurl or "signin" in newurl:
                raise RuntimeError("redirect to login (%s): cookie протух, "
                                   "обнови scripts/youdo_session.json" % newurl)
            print("redirect %s -> %s" % (exc.code, newurl), file=sys.stderr)
            return post(body, cookie, extra_headers, url=newurl, hops=hops + 1, token=token)
        raise


def items_of(obj):
    ro = obj.get("ResultObject") or {}
    return ro.get("Items") or []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--out", default="youdo/raw")
    ap.add_argument("--subs", default="all",
                    help="all | virtual | computer | dev |comma-separated ids")
    ap.add_argument("--virtual", default="true", choices=["true", "false"],
                    help="onlyVirtual; false пробовать если true даёт 0")
    ap.add_argument("--sleep", type=float, default=1.0)
    args = ap.parse_args()

    sess = json.load(open(args.session, encoding="utf-8"))
    cookie = sess.get("cookie", "")
    extra = sess.get("headers", {})
    token = sess.get("token", "")
    if not cookie:
        sys.exit("session.cookie пустой: скопируй cookie из devtools")

    if args.subs == "all":
        subs = ALL_SUBS
    elif args.subs == "virtual":
        subs = SUBS_VIRTUAL
    elif args.subs == "computer":
        subs = SUBS_COMPUTER
    elif args.subs == "dev":
        subs = SUBS_DEV
    else:
        subs = [int(x) for x in args.subs.split(",") if x.strip()]

    os.makedirs(args.out, exist_ok=True)
    for sid in subs:
        body = dict(BASE_BODY)
        body["sub"] = [sid]
        body["onlyVirtual"] = (args.virtual == "true")
        try:
            obj = post(body, cookie, extra, token=token)
            n = len(items_of(obj))
            if n == 0:
                body.pop("searchRequestId", None)
                obj = post(body, cookie, extra, token=token)
                n = len(items_of(obj))
        except Exception as exc:  # noqa: BLE001
            print("sub %s: ERROR %s" % (sid, exc))
            continue
        path = os.path.join(args.out, "sub_%s.json" % sid)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False)
        print("sub %s: %d items -> %s" % (sid, n, path))
        time.sleep(args.sleep)


if __name__ == "__main__":
    main()
