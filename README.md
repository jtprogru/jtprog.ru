# [jtprog.ru](https://jtprog.ru)

[![CI](https://github.com/jtprogru/jtprog.ru/actions/workflows/main.yaml/badge.svg)](https://github.com/jtprogru/jtprog.ru/actions/workflows/main.yaml)
[![License: MIT](https://img.shields.io/github/license/jtprogru/jtprog.ru)](LICENSE)
[![Content: CC BY-NC-ND 4.0](https://img.shields.io/badge/content-CC%20BY--NC--ND%204.0-lightgrey)](LICENSE-CONTENT.md)
![GitHub issues](https://img.shields.io/github/issues/jtprogru/jtprog.ru)

Личный блог про SRE, DevOps и системное администрирование — [jtprog.ru](https://jtprog.ru).

## Стек

- **[Hugo](https://gohugo.io/)** (Extended, версия закреплена в `mise.toml`).
- **Тема [`hugo-mishka`](https://github.com/jtprogru/hugo-mishka)** — собственная, подключена submodule'ом в `themes/mishka`.
- **GitHub Actions** + Makefile — сборка и `rsync` на VPS; mise устанавливает версии инструментов из `mise.toml`.
- Контент — markdown в `content/`, обложки — `assets/covers/`, метаданные проектов — `data/projects.yaml`.

## Структура

```txt
.
├── content/          # посты + одиночные страницы (about-me, archives, search, projects, donations, chat-rules, privacy-policy)
├── data/             # projects.yaml — источник для блока проектов и /projects/
├── assets/           # обложки и прочее, что должен пайплайнить Hugo
├── static/           # «как есть» — favicon, manifest, robots
├── layouts/          # override'ы поверх темы (если нужны)
├── archetypes/       # шаблоны фронтматтера для `hugo new`
├── scripts/          # хелперы: lastmod, типографика, mermaid- и math-prerender, IndexNow
├── themes/mishka/    # submodule на hugo-mishka
└── hugo.yaml         # единый конфиг сайта
```

## Локальная разработка

`mise.toml` закрепляет версии Hugo Extended, Node и Python для разработки и CI.
Команды и их зависимости описаны в `mise.toml` и Makefile. Mise tasks
запускают инструменты напрямую; можно пользоваться обоими интерфейсами.

```sh
# macOS: mise и системные зависимости
brew install mise librsvg
# Linux: установи mise по https://mise.jdx.dev/installing-mise.html
# и системные зависимости: git, rsync, librsvg2-bin (Debian/Ubuntu)
# make нужен, если пользуешься Makefile

mise trust
mise install
git submodule update --init --recursive      # подтянуть тему

# список задач
mise tasks
mise run help

# production-сборка
mise run build-prod
# та же команда напрямую через make, с инструментами mise
mise exec -- make build-prod

# dev-сервер с drafts/future/expired, без локальной dev-темы
mise exec -- hugo server -D -E -F

# снести все сборочные артефакты и кэши, чтобы собрать с нуля
mise run clean
```

`mise run` и `mise exec` работают без активации mise в shell. Обычные `make`
команды тоже доступны: они используют инструменты из текущего `PATH`.
Mise не устанавливает librsvg и npm-зависимости: для пререндера формул нужен
`mise exec -- npm ci` (Puppeteer также скачает браузер).

В mise параметры задаются через окружение: `PORT=1414 mise run serve`,
`PUBLIC_DIR=/tmp/jtprog-preview mise run build-prod`.
Для нового поста или страницы slug передаётся аргументом: `mise run new my-post`.
Также работает `SLUG=my-post mise run new`.

Mise загружает `.env`, `${ENV}/.env` и `~/.env` в этом порядке; отсутствующие
файлы пропускает, поздние значения перекрывают ранние, включая окружение.
По умолчанию `ENV=development`. Для mise эти файлы должны иметь dotenv-синтаксис
`KEY=value`; выражения Makefile вроде `?=` и `$(VAR)` здесь не поддерживаются.
`CONFIG`, `HOST`, `PORT`, `LOG_LEVEL`, `PUBLIC_DIR`, `HUGO_PROD` и `DEPLOY_*`
сохраняют значения по умолчанию из Makefile. `HUGO_PROD` и `RSYNC_ARGS` принимают
список флагов через пробел; например, `HUGO_PROD='' mise run build-prod`
отключает минификацию, если значение не переопределено в `.env`.

> `mise run serve`, как и `make serve`, использует локальную dev-тему: symlink `themes/mishka-dev → ~/Work/.../hugo-mishka`. Для него нужен отдельный checkout темы. Прод использует pinned-submodule `themes/mishka`.

## Новый пост

```sh
hugo new content/posts/<slug>/index.md
# или через make-обёртку:
make new SLUG=<slug>
# или через mise с закреплёнными инструментами:
mise run new <slug>
```

Архетип лежит в `archetypes/posts.md`. Cover-картинка — рядом с `index.md` (page bundle) **или** в `assets/covers/<slug>.{jpg,png,webp}` (общий).

Для одиночной страницы (about-me, donations и т.п.):

```sh
hugo new --kind page content/<slug>.md
# или через make-обёртку:
make new-page SLUG=<slug>
# или через mise:
mise run new-page <slug>
```

Архетип — `archetypes/page.md`.

## Деплой

При каждом push в `main` workflow `CI` собирает сайт и проверяет `public/`. Если проверка прошла, `rsync` отправляет файлы на VPS. Затем CI пингует Яндекс Вебмастер и отправляет изменённые URL в IndexNow. Итог приходит в Telegram. Для pull request запускается только проверка, без публикации.

При обновлении темы может измениться заголовок архива, хотя в `content/` нет ни одной правки. Поэтому после деплоя CI сохраняет в GitHub Actions артефакт `indexnow-metadata`: URL из проверенной карты сайта, их `title` и `description`. Для IndexNow он сравнивает эти данные с предыдущей успешной сборкой `main` и добавляет к изменениям из `content/` новые страницы и страницы с изменившимися метаданными. В отправку попадают только адреса из текущей карты, каждый один раз.

Если предыдущего артефакта нет, например при первом запуске или после истечения срока хранения, CI использует только изменения в `content/`. При пустом списке или неудачном деплое отправки нет.

Если автоматический запуск не сработал, выбери `main` в [Run workflow](https://github.com/jtprogru/jtprog.ru/actions/workflows/main.yaml) или запусти из CLI:

```sh
gh workflow run CI --ref main
```

Текущая версия `CI` разрешает деплой только из `main`. Не запускай старые ветки и теги вручную: GitHub возьмёт workflow из выбранной ревизии, а в ней этой проверки может ещё не быть.

## Скрипты

Всё, что лежит в `scripts/`, делится на две группы: регулярные хелперы (живут долго, могут пригодиться завтра) и разовые finalize'ы (фиксируют конкретную миграцию, оставлены для истории).

### Регулярные

| Скрипт | Зачем |
| --- | --- |
| `add_lastmod.py` | Бэкфилл `lastmod` во frontmatter постов (`content/**/index.md`), где он отсутствует — берёт значение из `date`. |
| `mermaid-prerender.py` | Оффлайн-рендер всех ```mermaid```-блоков в SVG → `assets/mermaid/<sha256>.svg`. Render hook темы встраивает их inline; runtime mermaid bundle грузится только если SVG не найден. Запускается через `make mermaid-render`. |
| `math-prerender.mjs` | Оффлайн-рендер LaTeX-формул (`$$..$$`, `\[..\]`, `\(..\)`) в PNG → `assets/math/<sha256>.png`. На сайте формулы по-прежнему рисует KaTeX в браузере, растр нужен парсерам без JS — прежде всего Telegram Instant View. Render hook `render-passthrough.html` кладёт URL картинки в `data-png`. Запускается через `make math-render`, наличие двойников проверяет `make math-check` в CI. Требует `npm ci` (puppeteer + katex). |
| `typograf.py` | Standalone Python 3 клиент ArtLebedev Typograf (stdlib-only). Используется как модуль из `typografy_md.py` и как CLI. |
| `typografy_md.py` | Прогон Typograf по Markdown с защитой кода, frontmatter, шорткодов, формул, ссылок и list-маркеров — типографируется только проза. |
| `indexnow.sh` | Готовит список URL для IndexNow. В CI получает текущий и предыдущий JSON от `check-site.py --indexnow`, без аргументов смотрит только на `git diff` по `content/`. Сами URL отправляет отдельный шаг CI. |
| `indexnow-full.sh` | Разовый сабмит **всех** URL сайта (источник — `sitemap.xml` с разворачиванием sitemap-index). Уместен после миграции домена или массового рефактора permalinks; в CI не дёргать. |

### Разовые finalize'ы (исторические)

Сценарии-склейки, которыми закрывались конкретные фичи: каждый чистит локи sandbox'а, коммитит подготовленные изменения в нужные ветки `hugo-mishka` и `jtprog.ru`, мержит и бампит submodule. Отдельно от своей фичи бессмысленны, но удобны как краткая летопись изменений.

- `migrate-to-mishka.sh` — финальные шаги переезда с PaperMod на mishka.
- `finalize-og-image.sh` — auto-resize обложек под og:image.
- `finalize-cache-bust.sh` — cache-bust по mtime для og:image.
- `finalize-cache-bust-everywhere.sh` — тот же cache-bust для in-page обложек (нужно для Telegram IV).
- `finalize-iv-img-fix.sh` — совместимость с Telegram Instant View: убрать `<p>`-обёртку вокруг одиночных картинок + cache-bust.

## Тема

Все правки темы делаю в репо [`hugo-mishka`](https://github.com/jtprogru/hugo-mishka) — он же прикреплён через symlink `themes/mishka-dev`. После публикации правок:

```sh
git -C themes/mishka pull origin main   # или: git submodule update --remote themes/mishka
git add themes/mishka
git commit -m "chore(theme): bump mishka with <что нового>"
```

## Лицензия

В репозитории две лицензии, потому что код и тексты живут по разным правилам:

- **Код** (конфиги Hugo, layout-override'ы, `scripts/`, CI, Makefile) — [MIT](LICENSE).
- **Тексты постов** из `content/` и **иллюстрации** — [CC BY-NC-ND 4.0](LICENSE-CONTENT.md): копировать можно, коммерчески использовать и переделывать — нет, атрибуция со ссылкой на оригинал обязательна.
- Права на обложки принадлежат мне: старые обложки категорий рисовал [Igan Pol](https://www.behance.net/iganpol) и они выкуплены, обложки к постам я делаю сам.

Подробности и рекомендованный формат ссылки на пост — в [LICENSE-CONTENT.md](LICENSE-CONTENT.md).

