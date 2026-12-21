#!/usr/bin/env python3
"""YouDo-конвейер: страницы списка -> карточки задач -> чистые записи + индекс.

stdlib (json/re) + curl для HTTP (urllib ловит 307/WAF). Запуск локальный
(здесь POST/GET к youdo недоступны). Сессия: scripts/youdo_session.json
(cookie + headers + token; Authorization шлётся только при непустом token).

Режимы:
  --pages N            собрать N страниц списка (POST page=1..N), склеить Items,
                        дедуп по Id, затем GET каждой новой карточки.
  --parse-only DIR     офлайн: разобрать сохранённые *.json (списки) и
                        *.html (карточки) без сети.
  --map-subs           сводка sub_id -> name с вердиктами и рекомендацией keep/drop.

Хранение (без БД, append-only flat files в data/youdo, gitignored):
  data/youdo/index.jsonl   мастер-индекс = состояние дедупа + источник map-subs
  data/youdo/tasks/chunk_NNNN.jsonl  полные чистые записи, фикс. размер (default 100)

Чистая запись карточки: id,url,title,category,category_code,sub_id,sub_name,
price,price_open,price_min,price_max,offers,views,is_virtual,is_vacancy,is_sbr,
is_b2b,is_fee_free,has_executor,is_suspicious,created,deadline,city,addr_count,
creator_finished,description(без HTML),verdict,chunk.
"""

from types import SimpleNamespace

import html as html_mod
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "py", os.path.join(HERE, "parse_youdo.py")
)
PY = importlib.util.module_from_spec(spec)
spec.loader.exec_module(PY)
spec_fy = importlib.util.spec_from_file_location(
    "fy", os.path.join(HERE, "fetch_youdo.py")
)
FY = importlib.util.module_from_spec(spec_fy)
spec_fy.loader.exec_module(FY)

BASE = "https://youdo.com"
API = BASE + "/api/tasks/tasks/"
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/148.0.0.0 Safari/537.36"
)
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
    "searchRequestId": "",
}
TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
NEXT = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S
)


def load_session(path):
    with open(path, encoding="utf-8") as fh:
        s = json.load(fh)
    return s.get("cookie", ""), s.get("headers") or {}, s.get("token") or ""


def headers(cookie, extra, token=None, json_body=False):
    h = {
        "accept": "application/json, text/plain, */*",
        "accept-language": "ru,en-US;q=0.9,en;q=0.8",
        "origin": BASE,
        "referer": BASE + "/tasks-all-opened-all",
        "user-agent": UA,
        "x-featuresetid": "1271",
        "x-requested-with": "XMLHttpRequest",
        "sec-ch-ua": '"Chromium";v="148", "Google Chrome";v="148", "Not/A)Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Linux"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "cookie": cookie,
    }
    if json_body:
        h["content-type"] = "application/json; charset=utf-8"
    if token:
        h["authorization"] = "Bearer " + token
    h.update({k.lower(): v for k, v in extra.items()})
    return h


def page_headers(cookie, extra):
    """Навигационные заголовки для GET карточки /t<id> (HTML, не API).

    API-заголовки (accept: json, x-requested-with) на page-endpoint дают
    цикл редиректов (curl 47). Карточку запрашиваем как обычный браузер.
    """
    h = {
        "accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,*/*;q=0.8"
        ),
        "accept-language": "ru,en-US;q=0.9,en;q=0.8",
        "user-agent": UA,
        "cookie": cookie,
        "sec-ch-ua": '"Chromium";v="148", "Google Chrome";v="148", "Not/A)Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Linux"',
        "sec-fetch-dest": "document",
        "sec-fetch-mode": "navigate",
        "sec-fetch-site": "none",
        "sec-fetch-user": "?1",
        "upgrade-insecure-requests": "1",
    }
    h.update({k.lower(): v for k, v in (extra or {}).items()})
    return h


def http(url, cookie, extra, token, body=None, hops=0):
    """curl-бэкенд (как restclient): urllib ловит 307/WAF, curl проходит.

    POST списка — API-заголовки; GET карточки — навигационные (иначе цикл
    редиректов). При сбое дампим цепочку Location, чтобы видеть петлю.
    """
    is_post = body is not None
    hdrs = (
        headers(cookie, extra, token, True) if is_post else page_headers(cookie, extra)
    )
    cmd = [
        "curl",
        "-sS",
        "-L",
        "--compressed",
        "--max-redirs",
        "5",
        "--max-time",
        "60",
        "-w",
        "\n%{http_code} %{url_effective} %{num_redirects}",
        url,
    ]
    for k, v in hdrs.items():
        cmd += ["-H", "%s: %s" % (k, v)]
    if is_post:
        cmd += ["--data", json.dumps(body)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    payload, _, tail = proc.stdout.rpartition("\n")
    code, _, rest = tail.partition(" ")
    eff, _, nred = rest.partition(" ")
    if proc.returncode != 0 or code != "200":
        dcmd = [
            "curl",
            "-sS",
            "-L",
            "--compressed",
            "--max-redirs",
            "8",
            "-D",
            "-",
            "-o",
            "/dev/null",
            url,
        ]
        for k, v in hdrs.items():
            dcmd += ["-H", "%s: %s" % (k, v)]
        if is_post:
            dcmd += ["--data", json.dumps(body)]
        d = subprocess.run(dcmd, capture_output=True, text=True)
        chain = [
            ln
            for ln in d.stdout.splitlines()
            if ln.lower().startswith(("location:", "http/"))
        ]
        print("redirect chain %s:\n%s" % (url, "\n".join(chain)), file=sys.stderr)
        raise RuntimeError(
            "curl %s: rc=%s code=%s redirects=%s eff=%s"
            % (url, proc.returncode, code, nred, eff)
        )
    print("http %s -> %s (%s redirs)" % (url, code, nred), file=sys.stderr)
    if any(w in eff for w in ("login", "auth", "signin")):
        raise RuntimeError("redirect to login (%s): cookie протух, обнови сессию" % eff)
    if is_post and not payload.lstrip().startswith("{"):
        raise RuntimeError("non-JSON ответ списка (WAF/login?): %.80s" % payload)
    return payload


def gen_list_requests(pages, subs, virtual):
    """N запросов списка: page=1..N, один и тот же sub-набор."""
    out = []
    for p in range(1, pages + 1):
        b = dict(BASE_BODY)
        b["page"] = p
        b["sub"] = list(subs)
        b["onlyVirtual"] = virtual
        out.append(b)
    return out


def concat_items(raw_texts):
    seen, items = set(), []
    for raw in raw_texts:
        try:
            obj, _ = json.JSONDecoder().raw_decode(raw)
        except ValueError:
            continue
        for it in (obj.get("ResultObject") or {}).get("Items") or []:
            i = it.get("Id")
            if i is None or i in seen:
                continue
            seen.add(i)
            items.append(it)
    return items


def clean_task(raw_html):
    """GET /t<id> -> чистая запись из __NEXT_DATA__.taskState.taskInfo."""
    m = NEXT.search(raw_html)
    if not m:
        return None
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return None
    ti = (
        ((d.get("props") or {}).get("initialState") or {}).get("taskState") or {}
    ).get("taskInfo")
    if not ti or not ti.get("id"):
        return None
    price = ti.get("price") or {}
    pr = ti.get("priceRange") or {}
    sub = ti.get("subCategoryInfo") or {}
    dates = ti.get("dates") or {}
    creator = (ti.get("creator") or {}).get("raw") or {}
    desc = html_mod.unescape(TAG.sub(" ", ti.get("description") or ""))
    desc = WS.sub(" ", desc).strip()
    tid = ti["id"]
    return {
        "id": tid,
        "url": BASE + "/t%d" % tid,
        "title": WS.sub(" ", ti.get("title") or "").strip(),
        "category": ti.get("categoryName"),
        "category_code": ti.get("categoryCode"),
        "sub_id": sub.get("id"),
        "sub_name": sub.get("name"),
        "price": price.get("amount"),
        "price_open": price.get("isOpen"),
        "price_min": pr.get("min"),
        "price_max": pr.get("max"),
        "offers": ti.get("offersCount"),
        "views": ti.get("viewCount"),
        "is_virtual": ti.get("isVirtual"),
        "is_vacancy": ti.get("isVacancy"),
        "is_sbr": ti.get("isSbr"),
        "is_b2b": ti.get("isB2B"),
        "is_fee_free": ti.get("isFeeFree"),
        "has_executor": ti.get("isHaveExecutor"),
        "is_suspicious": ti.get("isSuspicious"),
        "created": dates.get("creationDateTime"),
        "deadline": dates.get("needBeginDateTime"),
        "city": ti.get("city"),
        "addr_count": len(ti.get("addresses") or []),
        "creator_finished": creator.get("finishedTasks"),
        "description": desc,
    }


def read_index(out):
    """Append-only master index.jsonl — единственное состояние (без БД)."""
    path = os.path.join(out, "index.jsonl")
    if not os.path.exists(path):
        return []
    recs = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    recs.append(json.loads(line))
                except ValueError:
                    continue
    return recs


def known_ids(out):
    return {r.get("id") for r in read_index(out) if r.get("id") is not None}


def map_subs_report(out):
    """Сводка sub -> вердикты, чисто функционально из index.jsonl."""
    agg = {}
    for rec in read_index(out):
        key = (rec.get("sub_id"), rec.get("sub_name"))
        a = agg.setdefault(
            key, {"total": 0, "KEEP": 0, "people": 0, "grey": 0, "other": 0}
        )
        v = rec.get("verdict")
        a["total"] += 1
        a[v if v in ("KEEP", "people", "grey") else "other"] += 1
    lines = ["sub_id | name | total | KEEP | people | grey | other | verdict"]
    for (sid, name), a in sorted(agg.items(), key=lambda kv: -kv[1]["KEEP"]):
        keep = (
            "keep"
            if a["KEEP"]
            else ("drop" if a["people"] + a["grey"] >= a["total"] // 2 else "review")
        )
        lines.append(
            "%s | %s | %d | %d | %d | %d | %d | %s"
            % (
                sid,
                name,
                a["total"],
                a["KEEP"],
                a["people"],
                a["grey"],
                a["other"],
                keep,
            )
        )
    return "\n".join(lines)


def chunk_writer(out, chunk_size):
    os.makedirs(os.path.join(out, "tasks"), exist_ok=True)
    state = {"n": 0, "fh": None, "name": None}

    def write(rec):
        if state["fh"] is None or state["n"] >= chunk_size:
            if state["fh"]:
                state["fh"].close()
            idx = 1 + len(
                [
                    f
                    for f in os.listdir(os.path.join(out, "tasks"))
                    if f.startswith("chunk_")
                ]
            )
            state["name"] = "chunk_%04d.jsonl" % idx
            state["fh"] = open(
                os.path.join(out, "tasks", state["name"]), "a", encoding="utf-8"
            )
            state["n"] = 0
        rec["chunk"] = state["name"]
        state["fh"].write(json.dumps(rec, ensure_ascii=False) + "\n")
        state["fh"].flush()
        state["n"] += 1
        return state["name"]

    return write, state


def store(write, rec, verdict, out):
    rec = dict(rec)
    rec["verdict"] = verdict
    chunk = write(rec)
    with open(os.path.join(out, "index.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(
            json.dumps(
                {
                    k: rec.get(k)
                    for k in (
                        "id",
                        "url",
                        "sub_id",
                        "sub_name",
                        "category",
                        "title",
                        "price",
                        "price_open",
                        "price_max",
                        "offers",
                        "verdict",
                        "chunk",
                    )
                },
                ensure_ascii=False,
            )
            + "\n"
        )


def run(
    session=None,
    out="data/youdo",
    pages=0,
    subs="all",
    virtual="true",
    chunk_size=100,
    sleep=1.0,
    max_tasks=0,
    rescan=False,
    parse_only=None,
    map_subs=False,
    floor=1500,
):
    """Интерфейс для src/main.py. Без argparse — параметры приходят из main."""
    if session is None:
        session = "src/youdo/youdo_session.json"
    args = SimpleNamespace(
        session=session,
        out=out,
        pages=pages,
        subs=subs,
        virtual=virtual,
        chunk_size=chunk_size,
        sleep=sleep,
        max_tasks=max_tasks,
        rescan=rescan,
        parse_only=parse_only,
        map_subs=map_subs,
        floor=floor,
    )

    os.makedirs(args.out, exist_ok=True)
    write, state = chunk_writer(args.out, args.chunk_size)
    known = set() if args.rescan else known_ids(args.out)

    records = []
    if args.parse_only:
        for fn in sorted(os.listdir(args.parse_only)):
            path = os.path.join(args.parse_only, fn)
            raw = open(path, encoding="utf-8").read()
            if fn.endswith(".json"):
                for it in concat_items([raw]):
                    rec = {
                        "id": it.get("Id"),
                        "url": BASE + str(it.get("Url") or ""),
                        "title": it.get("Name"),
                        "category": it.get("CategoryFlag"),
                        "sub_id": None,
                        "sub_name": None,
                        "price": None,
                        "price_max": None,
                        "offers": it.get("OffersCount"),
                        "views": None,
                        "is_virtual": None,
                        "description": "",
                    }
                    records.append(rec)
            elif fn.endswith(".html"):
                rec = clean_task(raw)
                if rec:
                    records.append(rec)
    else:
        cookie, extra, token = load_session(args.session)
        subs = (
            FY.ALL_SUBS
            if args.subs == "all"
            else (
                FY.SUBS_VIRTUAL
                if args.subs == "virtual"
                else (
                    FY.SUBS_COMPUTER
                    if args.subs == "computer"
                    else (
                        FY.SUBS_DEV
                        if args.subs == "dev"
                        else [int(x) for x in args.subs.split(",")]
                    )
                )
            )
        )
        bodies = gen_list_requests(args.pages or 1, subs, args.virtual == "true")
        raws = []
        for i, b in enumerate(bodies, 1):
            try:
                raws.append(http(API, cookie, extra, token, body=b))
                print("page %d ok" % i, file=sys.stderr)
            except Exception as exc:  # noqa: BLE001
                print("page %d FAIL %s" % (i, exc), file=sys.stderr)
            time.sleep(args.sleep)
        items = concat_items(raws)
        print("items concat: %d" % len(items), file=sys.stderr)
        todo = [it for it in items if it.get("Id") not in known]
        if args.max_tasks:
            todo = todo[: args.max_tasks]
        for n, it in enumerate(todo, 1):
            tid = it["Id"]
            try:
                raw = http(BASE + "/t%d" % tid, cookie, extra, token)
                rec = clean_task(raw)
            except Exception as exc:  # noqa: BLE001
                print("task %d FAIL %s" % (tid, exc), file=sys.stderr)
                rec = None
            if rec is None:
                rec = {
                    "id": tid,
                    "url": BASE + "/t%d" % tid,
                    "title": it.get("Name"),
                    "category": it.get("CategoryFlag"),
                    "sub_id": None,
                    "sub_name": None,
                    "price": None,
                    "price_max": None,
                    "offers": it.get("OffersCount"),
                    "views": None,
                    "is_virtual": None,
                    "description": "",
                }
                rec["verdict"] = "login-wall"
            records.append(rec)
            print("task %d/%d %s" % (n, len(todo), tid), file=sys.stderr)
            time.sleep(args.sleep)

    for rec in records:
        if rec["id"] in known and not args.rescan:
            continue
        v = rec.get("verdict") or PY.verdict_of(
            " ".join(
                str(rec.get(k) or "")
                for k in ("title", "description", "sub_name", "category")
            ),
            rec.get("price") or None,
            floor=args.floor,
        )
        store(write, rec, v, args.out)
        known.add(rec["id"])
    if state["fh"]:
        state["fh"].close()

    if args.map_subs:
        print(map_subs_report(args.out))
    print(
        "stored %d records; index=%s/index.jsonl" % (len(records), args.out),
        file=sys.stderr,
    )
