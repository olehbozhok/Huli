# Розробка

## Що потрібно

1. Python 3.11 або новіший — для скриптів, збирання й тестів. Сторонніх бібліотек не потрібно.
1. uv (`uvx`) — запускає ruff і mypy без встановлення в проєкт.
1. Node.js 24 — для тестів JavaScript і перевірки типів (`npx` бере TypeScript 7 на час перевірки).
1. gh — за бажанням, для роботи з GitHub із командного рядка.

## Будова репозиторію

1. Файли мови в корені: `consolidated_rules.md`, `pronunciation.md`, `decisions.md`, `open_questions.md`, `to_translate.md`, `dictionary.tsv`. Що зберігає кожен — у [language.md](language.md#файли-мови).
1. `huli.py` — точка входу команд словника; `huli_dict/` — їхній код (див. [dictionary.md](dictionary.md)). Команди — у `cli.py`; ті, що змінюють рядки словника, — у `cli_add.py`, `cli_set.py`, `cli_rename.py` і `cli_remove.py`, спільне для них — у `cli_edit.py`, а самі зміни — у `edit.py` і `rename.py`. Спільне для всіх команд — у `console.py`. Слова Huli в написаному вручну тексті довідників шукає `occurrences.py`.
1. `format_md.py` — ставить `\` там, де два рядки тексту інакше злилися б в один абзац. Без аргументів працює з `consolidated_rules.md`, `pronunciation.md` і `to_translate.md`.
1. `site/` — сторінка (див. [page.md](page.md)); `site/jsconfig.json` — налаштування перевірки типів.
1. `tests/` — тести Python (`unittest`); `tests/html_check.py` — перевірка правильності HTML для тестів.
1. `tests/js/` — тести JavaScript (`node:test`). `contract.test.mjs` збирає справжній `data.json` через `python huli.py build` (інший Python — змінна `PYTHON`) і перевіряє пошук на ньому, разом зі швидкістю.
1. `.githooks/pre-commit` — хук перед комітом (див. [dictionary.md](dictionary.md#хук-перед-комітом)).
1. `.github/workflows/` — перевірки й публікація.
1. `pyproject.toml` — налаштування ruff і mypy.
1. `_site/` — результат `build`, не в git.

## Перевірки

Після правки `huli_dict/`, `huli.py`, `format_md.py` чи `tests/`:

1. `python -m unittest`
1. `uvx ruff check .`
1. `uvx ruff format --check .`
1. `uvx mypy`

Після правки `site/` чи `huli_dict/build.py`:

1. `node --test "tests/js/*.test.mjs"` — шаблон у лапках обов'язковий;
1. `npx -y -p typescript@7 tsc --noEmit -p site/jsconfig.json`.

Словник і довідники:

1. `python huli.py check --no-todo`
1. `python huli.py generate --check`
1. `python format_md.py --check`

Ті самі перевірки робить `check.yml` на GitHub.

## Локальний перегляд

1. `python huli.py serve` — збирає сторінку в `_site/` і показує її на http://127.0.0.1:8000/. Інший порт — `--port N`.
1. Сервер показує те, що зібрав під час запуску. Після правки словника, довідника чи `site/` його треба зупинити (Ctrl+C) і запустити знову, а в браузері оновити сторінку без кешу (Ctrl+F5).
1. `index.html` напряму з диска не відкривається: без сервера браузер не завантажує дані.

## CI

1. `check.yml` — на кожен push і pull request: `check --no-todo`, `generate --check`, `format_md.py --check`, `unittest`, ruff, ruff format, mypy, тести JavaScript і перевірка типів. Новіший push у ту саму гілку скасовує перевірку, що ще йде.
1. `pages.yml` — на push у `main` і вручну (Actions → pages → Run workflow): спершу викликає `check.yml`, потім `python huli.py build --out _site` і публікує `_site` на GitHub Pages. Якщо перевірка не пройшла, на сайті лишається попередня версія. Дві публікації одночасно не йдуть.

Один раз після першого злиття в `main`: Settings → Pages → Build and deployment → Source: **GitHub Actions**. Без цього публікація зупиняється з помилкою, що Pages вимкнено.

## Домовленості

1. Python — лише стандартна бібліотека; сторінка — HTML, CSS і JavaScript без залежностей і без збирача.
1. Коментарі, docstring і повідомлення скриптів — англійською. Документація й тексти інтерфейсу — українською; тексти сторінки зібрано в об'єкті `TEXT` у `site/js/view.js`.
1. Кожен JS-модуль починається з `// @ts-check`, типи описано в JSDoc, спільні — у `site/js/types.js`.
1. Чисту логіку тримають окремо від файлів і DOM: `huli_dict/` крім команд (`cli*.py`, `console.py`) і `files.py`, а на сторінці всі модулі, крім `app.js` і `view.js`. Її й тестують.
1. JSON збирання детермінований: ключі відсортовано, той самий вхід дає ті самі байти.
1. Форматування: ruff format (рядок до 100 знаків) для Python, prettier з `--print-width 100` для JS і CSS.

## Хук

Хук вмикають один раз після клонування:

```
git config core.hooksPath .githooks
```

Що він робить — у [dictionary.md](dictionary.md#хук-перед-комітом).
