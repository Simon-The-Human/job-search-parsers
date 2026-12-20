# job-search-parsers

Инструмент сканирования фриланс-площадок (YouDo, fl.ru, Авито). Единая точка
входа — `src/main.py`; остальные модули **без argparse**, только функции
`run(...)`. Чистый функциональный стиль, **без БД**: состояние — append-only
jsonl-файлы в `data/` (gitignored). Только stdlib Python + curl для HTTP.
Без uv, без poetry, без venv.

Руководство самодостаточно: все команды и флаги с дефолтами ниже — команды
запуска можно составлять отсюда, не читая код.

## Быстрый старт

```txt
nix run . -- daily --session src/youdo/youdo_session.json
```

Результат прогона:
- `data/flru/flru-<date>-<window>/flru.md` — новые задания fl.ru + описания;
- `data/youdo/index.jsonl` — новые записи YouDo (дописываются в мастер-индекс).

Эти два файла присылаются агенту на триаж. Ничего не перезаписывается.

## Архитектура (поток данных)

- **YouDo:** POST списка (`page=1..N`, набор sub) → склейка `Items` (дедуп по
  `Id`) → GET каждой новой карточки через curl (навигационные заголовки) →
  чистая запись из `__NEXT_DATA__ → taskState.taskInfo` → вердикт → append в
  `index.jsonl` + `tasks/chunk_NNNN.jsonl`.
- **fl.ru:** GET RSS (`?category=5`, один заголовок user-agent) → окно по
  pubDate → дедуп по `guid` (`seen.jsonl`) → GET карточки → описание только из
  `div.fl-project-content__description-text` → append в `flru.md` / `flru.jsonl`.
- **Авито:** офлайн-разбор сохранённой страницы/текста (страницы присылаются
  вручную, антибот блокирует прямой fetch).

## Состав

| Файл                                   | Назначение                                                   |
|----------------------------------------|--------------------------------------------------------------|
| `src/main.py`                          | единый CLI (argparse только здесь), подкоманды ниже          |
| `src/youdo/youdo_pipeline.py`          | `run()`: конвейер списка → карточки → index/chunks           |
| `src/youdo/parse_youdo.py`             | `run()`: офлайн-триаж + `verdict_of()`                       |
| `src/youdo/fetch_youdo.py`             | `run()`: per-sub POST-сборщик + константы SUBS               |
| `src/flru/rss_fetch.py`                | `run()`: fl.ru RSS, окно/дедуп/описания                      |
| `src/avito/parse_avito.py`             | `run()`: офлайн-разбор объявления Авито                      |
| `src/youdo/youdo_session.example.json` | шаблон сессии → `youdo_session.json` (gitignored)            |
| `src/*/sample_*`                       | обезличенные фикстуры для офлайн-прогонов                    |
| `flake.nix`                            | app `job-search` (default), checks ruff, devShell, formatter |
| `.envrc` / `.dir-locals.el`            | direnv `use flake` / prefs pylsp для eglot                   |

## Команды и флаги (полный справочник)

Общий вид: `nix run . -- <команда> [флаги]` (синоним `nix run .#job-search -- …`).
Внутри `nix develop`: `python3 src/main.py <команда> [флаги]`.

### daily — полный свип (fl.ru + YouDo)

| Флаг           | Тип                                | Дефолт                         | Смысл                                |
|----------------|------------------------------------|--------------------------------|--------------------------------------|
| `--session`    | PATH                               | `src/youdo/youdo_session.json` | сессия YouDo (cookie)                |
| `--data-root`  | DIR                                | `data`                         | корень хранилища (`flru/`, `youdo/`) |
| `--window`     | all\|3-days\|today                 | `all`                          | окно fl.ru по pubDate                |
| `--pages`      | N                                  | `3`                            | страниц списка YouDo                 |
| `--subs`       | all\|virtual\|computer\|dev\|id,id | `all`                          | подкатегории YouDo                   |
| `--virtual`    | true\|false                        | `true`                         | onlyVirtual                          |
| `--sleep`      | SEC                                | `1.0`                          | пауза между запросами                |
| `--min-budget` | N                                  | `1500`                         | пол бюджета (скрытый проходит)       |
| `--no-fetch`   | флаг                               | —                              | не ходить в карточки fl.ru           |

### youdo — конвейер YouDo

| Флаг           | Тип                                | Дефолт                         | Смысл                                    |
|----------------|------------------------------------|--------------------------------|------------------------------------------|
| `--session`    | PATH                               | `src/youdo/youdo_session.json` | сессия (cookie)                          |
| `--out`        | DIR                                | `data/youdo`                   | хранилище index/chunks                   |
| `--pages`      | N                                  | `3`                            | страниц списка (POST page=1..N)          |
| `--subs`       | all\|virtual\|computer\|dev\|id,id | `all`                          | набор подкатегорий                       |
| `--virtual`    | true\|false                        | `true`                         | onlyVirtual; false если true даёт 0      |
| `--chunk-size` | N                                  | `100`                          | записей на chunk-файл                    |
| `--sleep`      | SEC                                | `1.0`                          | пауза между запросами                    |
| `--max-tasks`  | N                                  | `0`                            | лимит новых карточек (0 = все)           |
| `--rescan`     | флаг                               | —                              | игнорировать дедуп, пересканировать      |
| `--parse-only` | DIR                                | —                              | офлайн: разобрать *.json/*.html без сети |
| `--map-subs`   | флаг                               | —                              | сводка sub → вердикты (keep/drop/review) |
| `--floor`      | N                                  | `1500`                         | пол бюджета для вердикта                 |

### flru — fl.ru RSS

| Флаг           | Тип                | Дефолт                              | Смысл                                    |
|----------------|--------------------|-------------------------------------|------------------------------------------|
| `--url`        | URL                | `https://www.fl.ru/rss/?category=5` | лента (Программирование)                 |
| `--window`     | all\|3-days\|today | `all`                               | окно по pubDate; label в имени каталога  |
| `--data-dir`   | DIR                | `data/flru`                         | хранилище seen + прогонов                |
| `--cookie`     | STR                | env `FLRU_COOKIE`                   | cookie для карточек (гостю может 403)    |
| `--no-fetch`   | флаг               | —                                   | не ходить в карточки (только заголовки)  |
| `--all`        | флаг               | —                                   | игнорировать seen-дедуп                  |
| `--min-budget` | N                  | `1500`                              | пол бюджета; скрытый (None) проходит     |
| `--keep`       | REGEX              | —                                   | фильтр по заголовку (регистронезависимо) |
| `--sleep`      | SEC                | `1.0`                               | пауза между карточками                   |

### triage — офлайн-триаж сохранённых ответов YouDo

| Флаг      | Тип   | Дефолт | Смысл                                     |
|-----------|-------|--------|-------------------------------------------|
| `files`   | glob… | —      | файлы `sub_<id>.json` (restclient-ответы) |
| `--csv`   | PATH  | —      | выгрузка CSV (utf-8-sig)                  |
| `--md`    | PATH  | —      | выгрузка Markdown                         |
| `--floor` | N     | `1500` | пол бюджета                               |

### fetch — per-sub POST-сборщик YouDo (сырые ответы)

| Флаг        | Тип                                | Дефолт         | Смысл                       |
|-------------|------------------------------------|----------------|-----------------------------|
| `--session` | PATH                               | **обязателен** | сессия (cookie)             |
| `--out`     | DIR                                | `youdo/raw`    | куда класть `sub_<id>.json` |
| `--subs`    | all\|virtual\|computer\|dev\|id,id | `all`          | подкатегории                |
| `--virtual` | true\|false                        | `true`         | onlyVirtual                 |
| `--sleep`   | SEC                                | `1.0`          | пауза между sub             |

### avito — разбор одного объявления

| Флаг         | Тип  | Дефолт             | Смысл                               |
|--------------|------|--------------------|-------------------------------------|
| `file`       | PATH | —                  | сохранённая страница HTML или текст |
| `-o`, `--md` | PATH | `avito-listing.md` | Markdown-разбор                     |
| `--json`     | PATH | —                  | JSON-разбор (опционально)           |

## Хранилище (`data/`, gitignored, ничего не затирается)

```txt
data/flru/seen.jsonl                  дедуп по guid (append-only)
data/flru/flru-<date>-<window>/flru.md     новые задания + описания (append)
data/flru/flru-<date>-<window>/flru.jsonl  то же в JSONL (append)
data/youdo/index.jsonl                мастер-индекс = дедуп + источник map-subs
data/youdo/tasks/chunk_NNNN.jsonl     полные чистые записи, по 100 на файл
```

Поля `index.jsonl`: `id, url, sub_id, sub_name, category, title, price,
price_open, price_max, offers, verdict, chunk`. Читать первым — дёшево.
Полная запись карточки (в chunk): id, url, title, category/category_code,
sub_id/sub_name, price/price_open/price_min/price_max, offers, views,
is_virtual/is_vacancy/is_sbr/is_b2b/is_fee_free/has_executor/is_suspicious,
created/deadline, city, addr_count, creator_finished, description (HTML
вычищен), verdict, chunk.

## Сессия и секреты

`src/youdo/youdo_session.json` (gitignored) из `youdo_session.example.json`:
`cookie` из devtools браузера, `headers` — доп. заголовки, `token` — пусто.
**Authorization шлётся только при непустом token**: пустой `Bearer` ломает
ответ (сервер отдаёт HTML-шелл вместо JSON). Cookie не коммитим.
Для fl.ru карточек опционально `FLRU_COOKIE` (или `--cookie`).

## Триаж (вердикты)

Порядок проверки: `grey` → `people` → `off-profile-site` → `vague-card` →
`off-profile` (нет IT-слов) → `below-floor` → `KEEP`.
- **Скрытый бюджет (None/0) проходит всегда**; `--floor`/`--min-budget` давит
  только известную цену.
- `login-wall` — карточка YouDo недоступна (редирект на login / протухла cookie).
- `--map-subs`: `KEEP>0` → keep; `people+grey ≥ половины` → drop; иначе review.
- SUBS: virtual = 12 id, computer = 9, dev = 9 (всего 30).

## Что присылать агенту

`data/youdo/index.jsonl` (новые строки за прогон — stderr пишет `stored N
records`) и `data/flru/flru-<date>-<window>/flru.md`, **если new > 0**.
Точечно, не мегабайтами HTML. Сырые ответы/контакты третьих лиц не шлём.

## Рецепты

```txt
nix run . -- daily --session src/youdo/youdo_session.json
nix run . -- flru --window today
nix run . -- flru --window 3-days --keep 'python|бот|парс|linux|сервер|мониторинг'
nix run . -- flru --window all --all --keep 'администрирование сервера|Telethon'
nix run . -- youdo --session src/youdo/youdo_session.json --pages 3 --subs all
nix run . -- youdo --map-subs
nix run . -- youdo --parse-only src/youdo --map-subs        # офлайн на фикстурах
nix run . -- triage youdo/raw/*.json --csv sweep.csv --md sweep.md
nix run . -- avito listing.html -o avito.md --json avito.json
nix run . -- youdo --rescan --max-tasks 20                  # пересканировать 20
```

## nix / Emacs

- app: `job-search` (он же `default`) → `nix run . -- …`; wrapper кладёт curl в PATH.
- devShell: `pylsp` (+all), `curl`, `ruff`; `nix develop` или `direnv allow`.
- checks: `ruff --select E,F,W --ignore E501` (`nix flake check`).
- formatter: `nixfmt-rfc-style` (алиас `pkgs.nixfmt`).

```txt
nix develop
emacs   # M-x eglot в python-буфере
# или: direnv allow   (.envrc: use flake)
```

```elisp
;; eglot: pylsp уже в PATH внутри devShell; при желании явно:
(with-eval-after-load 'eglot
  (add-to-list 'eglot-server-programs '(python-mode . ("pylsp"))))
;; lsp-mode: дефолтный клиент python — pylsp, настройка не нужна.
```

## Troubleshooting

- **curl: (47) Maximum redirects** на карточке — API-заголовки на HTML-эндпойнте
  гоняли петлю; карточки теперь идут с навигационными заголовками. При сбое в
  stderr дампится цепочка `Location` — пришли её агенту.
- **Редирект на login / `login-wall`** — протухла cookie, обнови `youdo_session.json`.
- **HTTP 307 на списке** — urllib ловил WAF; HTTP идёт через curl (как restclient).
- **fl.ru карточка 403** — гостевой доступ закрыт; добавь `FLRU_COOKIE`.
- **`nix run` не видит сессию** — исполняется store-копия; путь `--session`
  задавай относительно cwd, cookie в репо/store не класть.
- **flake видит tracked-состояние** — закоммить правки перед `nix run`.

## Модель совместной работы

Репозиторий = источник правды инструмента. Агент **читает** репо через GET по
raw-ссылкам (`https://raw.githubusercontent.com/<user>/<repo>/<branch>/...`) и
**не пишет** в GitHub. Правки вносит владелец: агент выдаёт unified-диффы
(patch-блоки), владелец применяет локально, коммитит, пушит; агент перепроверяет
чжением raw. Данные сканов присылаются точечно. Копия инструмента в workspace
агента — черновик до пуша владельцем.

**Секреты и данные:** `youdo_session.json`, `*_session.json`, `data/`, `raw/`,
`*.sqlite` — в `.gitignore`; в репозиторий не попадают.
