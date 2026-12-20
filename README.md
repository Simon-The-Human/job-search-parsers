# parser-tool

Общий инструмент парсинга площадок (YouDo, Авито, JobLab). Отделён от проекта
поиска работы: программа здесь (`src/<площадка>/`), данные сканов — вне репо
(`../youdo-data/`, локальные uploads). Только stdlib Python: без uv, без poetry, без venv.

## Состав

| Файл | Назначение |
|---|---|
| `src/youdo/youdo_pipeline.py` | конвейер: N страниц списка → склейка Items → GET карточек → чистые записи + индекс + sqlite-дедуп |
| `src/youdo/fetch_youdo.py` | per-sub POST-сборщик (совместимость) |
| `src/youdo/parse_youdo.py` | офлайн-триаж списков: grey/people/site/vague/off-profile/below-floor/KEEP |
| `src/avito/parse_avito.py` | офлайн-парсер страниц Авито (страницы присылаются вручную) |
| `src/joblab/parse_joblab.py` | офлайн-парсер JobLab |
| `src/youdo/youdo_session.example.json` | шаблон сессии → `youdo_session.json` (gitignored) |
| `src/*/sample_*` | фикстуры: список, обезличенная карточка `sample_task_card.html`, avito/joblab |
| `flake.nix` | apps (`nix run .#…`), checks (ruff), devShell (pylsp+all, ruff, sqlite), formatter |
| `.envrc` | direnv: `use flake` |
| `.dir-locals.el` | стандартные prefs плагинов pylsp для eglot |

## Запуск (корень репо)

```txt
nix develop          # или direnv allow / envrc в Emacs
nix run .#youdo-pipeline -- --pages 3 --subs all --virtual true --sleep 1 --out ../youdo-data
nix run .#youdo-pipeline -- --out ../youdo-data --map-subs
nix run .#youdo-pipeline -- --parse-only src/youdo --map-subs --out ../youdo-data   # офлайн на фикстурах
sqlite3 ../youdo-data/db.sqlite "select sub_name, verdict, count(*) from tasks group by 1,2"
```

Флаги: `--subs all|virtual|computer|dev|<id,id,...>`, `--virtual true|false`,
`--max-tasks M`, `--chunk-size N`, `--rescan`, `--session PATH`, `--out DIR`.

## Сессия

`youdo_session.json` (gitignored): `cookie` из браузера, `headers` — доп.
заголовки, `token` — пусто. **Authorization шлётся только при непустом token**:
пустой `Bearer` ломает ответ (сервер отдаёт HTML-шелл вместо JSON).

## Выводы

- `../youdo-data/db.sqlite` — дедуп/статусы уже просканированных задач.
- `../youdo-data/index.jsonl` — короткий мастер-индекс; читать первым.
- `../youdo-data/tasks/chunk_NNNN.jsonl` — полные чистые записи, по 100 на файл.

Данные сканов держим вне репо (`--out ../youdo-data`): в репо только код и
обезличенные фикстуры; контакты третьих лиц и cookie не коммитим.

Чистая запись карточки берётся из `__NEXT_DATA__ → taskState.taskInfo`:
id, url, title, category, sub_id, sub_name, price/price_min/price_max,
offers, views, is_virtual/is_vacancy/is_sbr/is_b2b/is_fee_free/has_executor/
is_suspicious, created/deadline, city, addr_count, creator_finished,
description (HTML вычищен), verdict, chunk.

## Emacs / pylsp без uv и poetry

devShell кладёт `pylsp` в PATH рядом с тем же python3, что и скрипки, —
eglot/lsp-mode подхватывают его автоматически, менеджер пакетов не нужен.
Рекомендуется `envrc` (`envrc-global-mode`): окружение из `.envrc` (flake, uv,
poetry) подхватывается per-buffer; `.dir-locals.el` остаётся стандартным.

```txt
# вариант A: вручную
nix develop
emacs   # M-x eglot в python-буфере

# вариант B: direnv (nix-direnv)
direnv allow   # .envrc в корне репо: use flake
```

```elisp
;; eglot: pylsp уже в PATH внутри devShell; при желании явно:
(with-eval-after-load 'eglot
  (add-to-list 'eglot-server-programs '(python-mode . ("pylsp"))))
;; lsp-mode: дефолтный клиент python — pylsp, настройка не нужна.
```

## Модель совместной работы (решение 19.12)

Репозиторий = источник правды инструмента. Публикуется только этот каталог
(секреты и данные закрыты `.gitignore`; локальный аудитор вне репо — опционален). Агент **читает** репо через
GET по raw-ссылкам (`https://raw.githubusercontent.com/<user>/<repo>/<branch>/...`)
и **не пишет** в GitHub: сети/git из его среды нет. Правки вносит владелец:
агент выдаёт минимальные unified-диффы или sed/однострочники в txt-блоках,
владелец применяет локально, коммитит, пушит; агент перепроверяет чтением raw.
Данные сканов (`index.jsonl`, `--map-subs`, сырые ответы) присылаются агенту
точечно, не мегабайтами HTML. Копия инструмента в workspace агента — черновик
до момента пуша владельцем.

**Секреты:** `youdo_session.json`, `uploads/`, `*.sqlite` — в `.gitignore`;
в репозиторий не попадают.
