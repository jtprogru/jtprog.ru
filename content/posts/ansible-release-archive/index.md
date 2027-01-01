---
title: 'Ansible: как разложить по хостам файлы из архива с релизом'
description: "Как разложить файлы из ZIP по группам хостов в Ansible, обработать шаблон и вложенный архив, запустить скрипт и проверить сессии PostgreSQL перед миграцией."
keywords:
  - Ansible
  - деплой из архива
  - group_vars
  - Jinja2
  - условия when
  - PostgreSQL
  - pg_stat_activity
  - SQL-миграции
date: 2027-01-01T18:54:23+03:00
lastmod: 2027-01-01T18:54:23+03:00
draft: false
tags:
  - Ansible
  - deployment
  - automation
  - PostgreSQL
categories: ["DevOps"]
cover:
  image: cover.png
  alt: 'На развилке group_vars пути файлов из release.zip расходятся: upgrade.sql идёт к мигратору, а app.conf — на web01 и web02.'
  caption: 'Создал «Мишка на сервере» · AI-assisted'
  relative: false
type: post
slug: 'ansible-release-archive'
aliases:
  - /ansible-release-archive/
params:
  math: false
---

Привет, `%username%`! Скачал ты архив с очередной сборкой. Внутри лежат `upgrade.sql` и `rollback.sql`. Оба подходят под маску `*.sql`. Если запускать в алфавитном порядке, то начинать придётся с отката. Хотя бы в этот раз точно не забудешь его проверить.

Это я к [вопросу про условия в Jinja2](https://github.com/jtprogru/jtprog.ru/issues/13), который в своё время не влез в статью про роли. Как понять, какой файл из сборки на какой хост отправить, что распаковать, что превратить в конфиг, а что запустить? И как перед заливкой SQL проверить, что в базе никто не сидит?

В том же issue был ещё один вопрос: [как прошить несколько плат, если у сборщика один `.config` на всех](/posts/ansible-firmware/).

**TL;DR:** хосты выбираем через группы инвентаря, имена нужных файлов берём из `group_vars`. На весь деплой нам хватит одного `when`.

{{< callout type="note" >}}
По ходу дела пригодятся [инвентарь Ansible](/posts/ansible-basic/), [переменные в ролях](/posts/ansible-roles/) и [шпаргалка по psql](/posts/psql-cli/).
{{< /callout >}}

## Что ты узнаешь из списка файлов

Соберём себе такой релиз. Понадобятся `ansible-core`, Bash, `/bin/sh`, `grep`, `mktemp`, `zip` и `unzip` от Info-ZIP, тестовый PostgreSQL с `psql` и `createdb`. Нужны права создать тестовую базу и таблицу в ней. Всё делаем в пустой директории на одной машине, без `sudo`. Пример проверен на macOS с `ansible-core` 2.22.1 и PostgreSQL 19. Параметр `default` у `lookup('ansible.builtin.env', …)` появился в `ansible-core` 2.13.

```bash
mkdir src group_vars
printf '%s\n' 'port={{ app_port }}' > src/app.conf.j2
printf '%s\n' 'body { color: navy; }' > src/site.css
printf '%s\n' 'set -eu' 'grep -Eq "^port=[0-9]+$" app.conf' > src/check.sh
printf '%s\n' 'CREATE TABLE IF NOT EXISTS demo (id integer PRIMARY KEY);' > src/upgrade.sql
printf '%s\n' 'SELECT 1 / 0;' > src/rollback.sql
(
  cd src || exit 1
  zip -q assets.zip site.css
  zip -q ../release.zip app.conf.j2 assets.zip check.sh upgrade.sql rollback.sql
)
unzip -Z1 release.zip
```

В `rollback.sql` специально положил деление на ноль. Если плейбук решит выполнить всё подряд, узнаем сразу.

`unzip -Z1` покажет тебе имена пяти файлов. А откуда ты узнаешь, что `check.sh` надо запустить на веб-сервере **после** того, как там появится `app.conf`? Можешь, конечно, прочитать скрипт. Поздравляю, пока что без тебя деплой не работает.

Я бы договорился с человеком, который собирает релиз, о назначении файлов. Если состав каждый раз разный, пусть вместе со сборкой отдаёт опись с версиями и именами. Иначе при откате придётся вспоминать, [какие конфиги и миграции шли в комплекте с этой версией](/posts/sre-recipes-summary/#gitops-версии-и-самодостаточный-релиз). А решение, какой скрипт можно исполнить и на какой группе хостов, я бы оставил в репозитории с плейбуком. Появление в архиве `debug.sh` само по себе прав на запуск не даёт.

## Где распаковывать архив

У `ansible.builtin.template` есть занятная для этой задачи [особенность](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/template_module.html): `src` он ищет на машине, с которой ты запускаешь Ansible. Если ты распаковал архив через `unarchive` только на десяти удалённых серверах, это ещё не значит, что у тебя появился распакованный шаблон на управляющей машине.

Поэтому распакуем релиз один раз во временную директорию на управляющей машине. Из вложенного архива достанем только нужную статику. Для каждого запуска берём чистую директорию, а то недостающий в сегодняшней сборке `upgrade.sql` запросто найдётся во вчерашней.

```bash
unset RELEASE_DIR
stage=$(mktemp -d) && (
  unzip -q release.zip -d "$stage" || exit 1
  unzip -q "$stage/assets.zip" site.css -d "$stage/static" || exit 1
  for file in app.conf.j2 static/site.css check.sh upgrade.sql; do
    test -f "$stage/$file" && test -s "$stage/$file" || {
      echo "Нет файла или он пуст: $file" >&2
      exit 1
    }
  done
) && export RELEASE_DIR="$stage"
```

Если проверка упала, дальше не идём. `RELEASE_DIR` экспортируем только после успеха, чтобы случайно не подсунуть плейбуку недораспакованный релиз. Это пример для своей сборки. Чужой ZIP я бы не распаковывал на раннере с доступом к продакшену. Сначала проверь [происхождение и целостность артефакта](/posts/iac-tooling-supply-chain/) по доверенному источнику. Шаблон Jinja2 тоже берём только из проверенной сборки: Ansible обрабатывает его на управляющей машине.

## Кому что достанется

Вот `inventory.yml`. Для экономии железа все три хоста ходят на `localhost`. В группе `migration` ровно один хост, с которого есть доступ к базе. Это может быть и отдельный раннер с `psql`, ему совершенно необязательно жить на сервере PostgreSQL.

```yaml
all:
  vars:
    ansible_connection: local
    release_dir: "{{ lookup('ansible.builtin.env', 'RELEASE_DIR', default=undef()) }}"
  children:
    migration:
      hosts:
        migrator:
    web:
      hosts:
        web01:
        web02:
          app_port: 8081
          serve_static: false
```

В `group_vars/web.yml` описываем обычный веб-сервер:

```yaml
app_port: 8080
serve_static: true
app_dir: "{{ playbook_dir }}/{{ inventory_hostname }}"
config_src: app.conf.j2
static_src: static/site.css
check_script: check.sh
```

Для `web02` два параметра уже переопределили в инвентаре. А вот содержимое `group_vars/migration.yml`:

```yaml
db_name: release_lab
migration_sql: upgrade.sql
```

Теперь на вопрос «А где у тебя условие, по которому на `web02` не надо заливать SQL?» у меня ответ простой: `web02` в группу `migration` не входит. Всё. Даже `when` писать не пришлось.

## В базе точно никого нет?

Открой `psql` и отойди за кофе. В [pg_stat_activity](https://www.postgresql.org/docs/current/monitoring-stats.html#MONITORING-PG-STAT-ACTIVITY-VIEW) у тебя будет `state = 'idle'`. Запрос ты сейчас не выполняешь, а подключение к базе у тебя есть. Ещё веселее, если перед кофе ты успел сделать `BEGIN` и чего-нибудь обновить. Получишь `idle in transaction` и вполне можешь держать блокировки.

А если ты вышел из `psql`, а подключения тут же появились снова, посмотри, [кто в приложении открывает соединения с базой](/posts/async-calls-connection-audit/#шаг-1-инвентаризация-точек-выхода-в-сеть). В том разборе, например, на каждый запрос к сервису заводился новый пул.

Для примера договоримся так: **в целевой базе не должно быть других клиентских подключений**, включая простаивающие. Если хоть одно видим или не можем определить тип чужого процесса в этой базе, останавливаем выкладку. Вот первая часть `site.yml`:

```yaml
- hosts: migration
  gather_facts: false
  any_errors_fatal: true
  tasks:
    - name: Проверить, что исполнитель миграции один
      ansible.builtin.assert:
        that: groups['migration'] | length == 1

    - name: Проверить подключения и применить SQL в одной транзакции
      ansible.builtin.command:
        argv: [psql, -X, -v, ON_ERROR_STOP=1, '-1', -d, "{{ db_name }}", -f, '-']
        stdin: |
          DO $$
          BEGIN
            IF EXISTS (
              SELECT 1 FROM pg_stat_activity
              WHERE datname = current_database()
                AND (backend_type = 'client backend' OR backend_type IS NULL)
                AND pid <> pg_backend_pid()
            ) THEN
              RAISE EXCEPTION 'В базе есть другой клиент или процесс неизвестного типа';
            END IF;
          END $$;
          {{ lookup('ansible.builtin.file', release_dir ~ '/' ~ migration_sql) }}
```

`pid <> pg_backend_pid()` — это чтобы не обнаружить в базе самого себя. А вот `OR backend_type IS NULL` я бы оставил даже после успешного теста с двумя окнами `psql`.

Если в обоих окнах ты зашёл одной ролью, всё прекрасно. А теперь пусть приложение подключится под своей ролью, а мигратор — под своей, без `pg_read_all_stats` и доступа к роли приложения. В PostgreSQL 19 мигратор видит строку чужой сессии, но в поле `backend_type` получает `NULL`. Одно только сравнение с `'client backend'` эту строку отфильтрует. С условием выше можем заодно остановиться на фоновом процессе со скрытым типом. Я лучше выясню, кто это, чем начну миграцию при живом клиенте.

`-f -` говорит [psql](https://www.postgresql.org/docs/current/app-psql.html) читать команды из стандартного ввода, `-X` отключает настройки из `psqlrc`, `-1` оборачивает команды в транзакцию. `'-1'` взял в кавычки, иначе YAML увидит число.

С `ON_ERROR_STOP=1` при первой SQL-ошибке в нашем скрипте `psql` остановится, откатит транзакцию и вернёт код `3`. Это код `psql`, его увидишь в поле `rc` у таски, а не в `$?` после `ansible-playbook`. А [any_errors_fatal](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_error_handling.html) не даст Ansible после этого перейти к следующему play и радостно разложить конфиги на оба веб-сервера.

## Где же обещанные кондишины

Дополни тот же `site.yml` вторым play:

```yaml
- hosts: web
  gather_facts: false
  tasks:
    - name: Создать каталог приложения
      ansible.builtin.file:
        path: "{{ app_dir }}"
        state: directory
        mode: '0750'

    - name: Собрать конфиг для этого хоста
      ansible.builtin.template:
        src: "{{ release_dir }}/{{ config_src }}"
        dest: "{{ app_dir }}/app.conf"
        mode: '0640'

    - name: Скопировать CSS туда, где раздаём статику
      ansible.builtin.copy:
        src: "{{ release_dir }}/{{ static_src }}"
        dest: "{{ app_dir }}/site.css"
        mode: '0644'
      when: serve_static

    - name: Проверить конфиг на самом хосте
      ansible.builtin.script:
        cmd: "{{ release_dir }}/{{ check_script }}"
        executable: /bin/sh
        chdir: "{{ app_dir }}"
      changed_when: false
```

Вот он, весь наш `when: serve_static`. Да, без `{{ }}`. Если завтра выключишь раздачу статики на `web01`, таска пропустит копирование. Вчерашний `site.css` сам не исчезнет, для удаления нужна отдельная таска с `state: absent`.

Скрипт ищет строку `port=` с одними цифрами после знака равенства. Влезает ли порт в допустимый диапазон, он не проверяет. `changed_when: false` стоит потому, что скрипт только читает конфиг. Если твой `install.sh` при каждом запуске ставит ещё один экземпляр приложения, эта строчка поменяет отчёт Ansible, но не поведение скрипта.

## Что с этим делать на практике

На отдельном тестовом PostgreSQL создай пустую базу. `createdb` и плейбук запускай от одного пользователя, с одинаковыми настройками подключения. В первом терминале оставь `psql` открытым:

```bash
createdb release_lab
psql -X -d release_lab
```

Во втором, где распаковывал архив и выставлял `RELEASE_DIR`, запусти:

```bash
ansible-playbook -i inventory.yml site.yml
```

Ждём ошибку `В базе есть другой клиент или процесс неизвестного типа`. Директорий `web01` и `web02` пока быть не должно. В первом терминале набери `\q`, во втором повтори запуск и посмотри, что получилось:

```bash
ansible-playbook -i inventory.yml site.yml
psql -X -d release_lab -c '\d demo'
grep port web*/app.conf  # web01 — 8080, web02 — 8081
ls web*/site.css         # только web01/site.css
```

## Тонкие места, на которых легко споткнуться

- **Проверка сессий — это снимок.** Между `SELECT` и первым `ALTER TABLE` вполне успеет подключиться новый клиент. Даже в одной транзакции. Если нужна тишина на всё время работ, сначала перекрой новые подключения приложения, останови воркеры и осуши пулы. Оставь доступ мигратору, проверь остаток сессий и только потом запускай миграцию.
- **Пропущенный play не считается упавшим.** Если в `migration` два хоста, `assert` упадёт. А если ни одного? Тогда и `assert` запускать негде. Тот же эффект получишь с `--limit web`: Ansible напишет `skipping: no hosts matched` и пойдёт раскладывать конфиги. В [пайплайне GitLab CI](/posts/gitlab-ci/) я бы проверял состав группы на управляющей машине до запуска плейбука и разрешал выкладку только после успешной миграции.
- **Повторный запуск.** `CREATE TABLE IF NOT EXISTS` в примере можно прогнать повторно, но совпадение структуры существующей таблицы он не проверяет. У `migrator` всё равно увидишь `changed=1`: модуль `command` знает, что запустил `psql`, а не что тот поменял в базе. `UPDATE accounts SET balance = balance * 2` я бы так гонять не стал. Для настоящих миграций возьми инструмент с журналом версий и блокировкой параллельных запусков. И не заворачивай в `-1` скрипты, которые сами управляют транзакциями или содержат `CREATE INDEX CONCURRENTLY`.

А теперь положи в следующую сборку `rollback.sql`, `rollback_old.sql` и для верности `rollback_old_final.sql`. Если ответ на вопрос «какой из них запустится при деплое?» ты можешь дать, не открывая архив, значит, с условиями у тебя всё в порядке.
