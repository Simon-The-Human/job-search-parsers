# parser-tool

Общий инструмент парсинга площадок (YouDo, Авито, JobLab). Отделён от проекта
поиска работы: программа здесь, данные сканов — в корне проекта (`youdo/`,
`uploads/`). Только stdlib Python: без uv, без poetry, без venv.

## Состав

| Файл | Назначение |
|---|---|
| `youdo_pipeline.py` | конвейер: N страниц списка → склейка Items → GET карточек → чистые записи + индекс + sqlite-дедуп |
| `fetch_youdo.py` | старый per-sub POST-сборщик (оставлен для совместимости) |
| `parse_youdo.py` | офлайн-триаж списков: grey/people/site/vague/off-profile/below-floor/KEEP |
| `parse_avito.py` | офлайн-парсер страниц Авито (страницы присылаются вручную) |
| `parse_joblab.py` | офлайн-парсер JobLab |
| `youdo_session.example.json` | шаблон сессии; скопируй в `youdo_session.json` и вставь cookie |
| `sample_*` | фикстуры для офлайн-тестов |
| `flake.nix` | devShell: python3 + pylsp + sqlite |
| `.envrc` | direnv: `use flake` |

## Запуск (из корня проекта)

```txt
nix develop          # или direnv allow (см. .envrc в корне и здесь)
python3 tools/parsers/youdo_pipeline.py --pages 3 --subs all --virtual true --sleep 1
python3 tools/parsers/youdo_pipeline.py --map-subs
python3 tools/parsers/youdo_pipeline.py --parse-only youdo/raw --map-subs   # офлайн
sqlite3 youdo/db.sqlite "select sub_name, verdict, count(*) from tasks group by 1,2"
```

Флаги: `--subs all|virtual|computer|dev|<id,id,...>`, `--virtual true|false`,
`--max-tasks M`, `--chunk-size N`, `--rescan`, `--session PATH`, `--out DIR`.

## Сессия

`youdo_session.json` (gitignored): `cookie` из браузера, `headers` — доп.
заголовки, `token` — пусто. **Authorization шлётся только при непустом token**:
пустой `Bearer` ломает ответ (сервер отдаёт HTML-шелл вместо JSON).

## Выводы

- `youdo/db.sqlite` — дедуп/статусы уже просканированных задач.
- `youdo/index.jsonl` — короткий мастер-индекс; читать первым.
- `youdo/tasks/chunk_NNNN.jsonl` — полные чистые записи, по 100 на файл.

Чистая запись карточки берётся из `__NEXT_DATA__ → taskState.taskInfo`:
id, url, title, category, sub_id, sub_name, price/price_min/price_max,
offers, views, is_virtual/is_vacancy/is_sbr/is_b2b/is_fee_free/has_executor/
is_suspicious, created/deadline, city, addr_count, creator_finished,
description (HTML вычищен), verdict, chunk.

## Emacs / pylsp без uv и poetry

devShell кладёт `pylsp` в PATH рядом с тем же python3, что и скрипки, —
eglot/lsp-mode подхватывают его автоматически, менеджер пакетов не нужен.

```txt
# вариант A: вручную
nix develop
emacs   # M-x eglot в python-буфере

# вариант B: direnv (nix-direnv)
direnv allow   # .envrc в корне: use flake ./tools/parsers
```

```elisp
;; eglot: pylsp уже в PATH внутри devShell; при желании явно:
(with-eval-after-load 'eglot
  (add-to-list 'eglot-server-programs '(python-mode . ("pylsp"))))
;; lsp-mode: дефолтный клиент python — pylsp, настройка не нужна.
```

## Модель совместной работы (решение 19.12)

Репозиторий = источник правды инструмента. Публикуется только этот каталог
(аудит `audit_secrets.py` → exit 0 перед коммитом). Агент **читает** репо через
GET по raw-ссылкам (`https://raw.githubusercontent.com/<user>/<repo>/<branch>/...`)
и **не пишет** в GitHub: сети/git из его среды нет. Правки вносит владелец:
агент выдаёт минимальные unified-диффы или sed/однострочники в txt-блоках,
владелец применяет локально, коммитит, пушит; агент перепроверяет чтением raw.
Данные сканов (`index.jsonl`, `--map-subs`, сырые ответы) присылаются агенту
точечно, не мегабайтами HTML. Копия инструмента в workspace агента — черновик
до момента пуша владельцем.

**Секреты:** `youdo_session.json`, `uploads/`, `*.sqlite` — в `.gitignore`;
в репозиторий не попадают.
