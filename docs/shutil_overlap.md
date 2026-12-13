# Обёртки `shutil` и пересечение с `os_script`

Цель: добавить в `os_script/os_script.py` обёртки для **всех** публичных функций стандартной библиотеки Python `shutil`. Перед реализацией этот документ фиксирует:

- **публичный API** `shutil` (функции, исключения, заметные атрибуты)
- **пересечение** с уже существующими функциями `os_script` (по `docs/important_functions.md` и `os_script/os_script.py`)
- **различия в поведении**, которые важны при проектировании обёрток
- конкретные **предложения по слиянию и миграции**

Источник списка `shutil`: документация Python, `shutil — High-level file operations`
(`https://docs.python.org/3/library/shutil.html`).

---

## Публичный API `shutil` (функции)

### Файлы и каталоги

- `copyfileobj(fsrc, fdst, length=...)` — копировать поток в поток.
- `copyfile(src, dst, *, follow_symlinks=True)` — копировать содержимое файла без метаданных.
- `copymode(src, dst, *, follow_symlinks=True)` — скопировать только биты прав.
- `copystat(src, dst, *, follow_symlinks=True)` — скопировать права, atime/mtime и флаги.
- `copy(src, dst, *, follow_symlinks=True)` — скопировать файл (данные + права).
- `copy2(src, dst, *, follow_symlinks=True)` — как `copy`, плюс метаданные через `copystat`.
- `ignore_patterns(*patterns)` — фабрика фильтра для `copytree`.
- `copytree(src, dst, symlinks=False, ignore=None, copy_function=copy2, ignore_dangling_symlinks=False, dirs_exist_ok=False)` — рекурсивно скопировать дерево каталогов.
- `rmtree(path, ignore_errors=False, onerror=None, *, onexc=None, dir_fd=None)` — рекурсивно удалить дерево каталогов.
  - `rmtree.avoids_symlink_attacks` (атрибут `bool`: устойчива ли реализация к атаке через symlink).
- `move(src, dst, copy_function=copy2)` — переместить файл или дерево; между файловыми системами — copy + delete.
- `disk_usage(path)` — `total` / `used` / `free` раздела в байтах.
- `chown(path, user=None, group=None, *, dir_fd=None, follow_symlinks=True)` — сменить владельца (только Unix).
- `which(cmd, mode=os.F_OK | os.X_OK, path=None)` — путь к исполняемому файлу в `PATH`.

### Архивы

- `make_archive(base_name, format, root_dir=None, base_dir=None, verbose=None, dry_run=None, owner=None, group=None, logger=None)` — создать архив.
- `get_archive_formats()` — список форматов упаковки.
- `register_archive_format(name, function, extra_args=None, description='')` — зарегистрировать свой упаковщик.
- `unregister_archive_format(name)` — снять регистрацию упаковщика.
- `unpack_archive(filename, extract_dir=None, format=None, *, filter=None)` — распаковать архив.
- `register_unpack_format(name, extensions, function, extra_args=None, description='')` — зарегистрировать свой распаковщик.
- `unregister_unpack_format(name)` — снять регистрацию распаковщика.
- `get_unpack_formats()` — список форматов распаковки.

### Терминал

- `get_terminal_size(fallback=(columns, lines))` — размер окна терминала.

---

## Публичный API `shutil` (исключения)

- `shutil.Error` — подкласс `OSError`, собирает ошибки многофайловой операции.
- `shutil.SameFileError` — `copyfile()` поднимает его, если источник и назначение — один и тот же файл.
- `shutil.SpecialFileError` — попытка скопировать именованный канал (pipe).

---

## Пересечение с текущим `os_script`

Опора: `docs/important_functions.md` и точечная проверка `os_script/os_script.py`.

### Сильное пересечение (одна и та же задача)

- `os_script.which` ↔ `shutil.which`
  - Уже тонкая обёртка над `shutil.which`, возвращает `Path`.
- `copy_file`, `cp`, `copy_file_with_progress`, `copy_file_write_changed_blocks`
  ↔ `shutil.copy*`, `shutil.copyfileobj`, `shutil.copystat`, `shutil.copytree`
  - `copy_file` внутри вызывает `shutil.copy2(...)`, затем дополнительно пытается перенести «время создания».
  - `copy_file_with_progress` использует `shutil.copyfileobj(...)` и `shutil.copystat(...)`.
  - `copy_file_write_changed_blocks` при необходимости вызывает `shutil.copystat(...)`.
- `rmdir`, `rm` ↔ `shutil.rmtree`
- `mv` ↔ `shutil.move`
- `chown` ↔ `shutil.chown`

### Рядом, но не один в один

- `chmod` задаёт права; `shutil.copymode` копирует права с другого файла.
- `get_file_size`, `get_dir_size` — размер объекта или дерева; `shutil.disk_usage` — свободное и занятое место на разделе.
- `same_fs(...)` концептуально рядом с выбором стратегии `shutil.move` (rename или copy + delete), но прямого аналога в `shutil` нет.

---

## Важные различия в поведении

Ниже — конкретные расхождения между семантикой `shutil` и текущими хелперами `os_script`. Их нужно учесть до обёрток, иначе они всплывут при реализации.

### 1) Копирование дерева: `copy_files` / `cp(dir, ...)` и `shutil.copytree`

В `os_script/os_script.py` функция `copy_files(...)` сейчас:

- в docstring обещает сохранять структуру каталогов, но фактически **сплющивает** дерево в назначение через `destination_dir / file_to_copy.name` (файлы `a/x.txt` и `b/x.txt` сталкиваются).
- проверяет `if not destination_dir.is_dir(): raise NotADirectoryError(...)` и только потом вызывает `destination_dir.mkdir(..., exist_ok=True)`. Если каталог назначения ещё не существует, `is_dir()` возвращает False, и функция падает до создания каталога.

Это существенно отличается от `shutil.copytree(src, dst, dirs_exist_ok=...)`: дерево сохраняется, а существующий или отсутствующий каталог назначения обрабатывается через `dirs_exist_ok`.

### 2) Рекурсивное удаление: `rm(recursive=True)` и `shutil.rmtree`

`shutil.rmtree(path)` удаляет непустое дерево.

В `os_script/os_script.py` при `rm(path, recursive=True)` для каталога вызывается `Path.rmdir()`, а он удаляет только **пустой** каталог.

Значит, `rm(..., recursive=True)` сейчас не равен «рекурсивному удалению». Отдельная `rmdir(..., recursive=True)` делает ручную рекурсию.

### 3) Перемещение между файловыми системами: `mv` и `shutil.move`

- `os_script.mv` использует `Path.rename`. Это надёжно работает, когда источник и назначение на одной файловой системе / одном mount.
- `shutil.move` при невозможности rename переходит на copy + delete (переход между файловыми системами).

Если цель — поведение как у GNU `mv`, ближе `shutil.move`.

### 4) Метаданные: `copy2` и текущий `copy_file`

`shutil.copy2` пытается сохранить метаданные через `copystat`.

Текущий `copy_file` делает:

- `shutil.copy2(...)`
- затем `set_file_create_time(destination, get_file_create_time(source))`

Это дополнительный слой семантики. На Unix `get_file_create_time` в большинстве случаев возвращает `ctime`; на Linux `set_file_create_time` по умолчанию ничего не делает.

Тонкая обёртка над `shutil.copy2` **не должна** вызывать эту дополнительную логику, если `os_script.copy2` не задуман как что-то более сильное или иное, чем stdlib `copy2`.

### 5) Платформы: `chown`

- `shutil.chown` доступен на Unix (Linux/macOS/*BSD) и поддерживает `dir_fd` и `follow_symlinks`.
- Текущий `os_script.chown` явно отвергает не-Linux (проверка `is_linux()`) и не поддерживает `dir_fd` / `follow_symlinks`.

### 6) Типы возврата и «толщина» обёртки

Многие функции `shutil` возвращают строку или путь (`copy`, `copy2`, `copyfile` возвращают `dst`). Текущая обёртка `which` возвращает `Path`.

До реализации обёрток нужно выбрать стиль:

- **тонкие и совместимые**: сигнатуры, типы возврата и исключения максимально близки к `shutil`
- **в стиле `os_script`**: принимают `Path | str` и где уместно возвращают `Path`

От этого зависят пользователи библиотеки и стратегия тестов.

---

## Предложения по слиянию и обёрткам

### Рекомендация: два слоя (тонкие обёртки + удобные алиасы)

Чтобы сюрпризов было меньше, цель «обернуть все функции `shutil`» лучше трактовать как *тонкие обёртки*, а текущие удобные хелперы оставить отдельным слоем.

Конкретно:

- **Слой A (тонкие обёртки)**: `copy2`, `copytree`, `rmtree`, `move` и остальные — сигнатуры как у `shutil`, поведение максимально близко к stdlib.
- **Слой B (удобства)**: короткие команды и расширенное поведение: `cp`, `mv`, `rm`, `copy_file_with_progress`, `copy_file_write_changed_blocks` и т.д.

Так сохраняется привычная модель stdlib и остаются дополнительные утилиты.

### Предложения по функциям

#### `which`

- **Оставить** `os_script.which` (это уже обёртка).
- Имеет смысл расширить аннотацию типа до `str | bytes`, чтобы совпасть с `shutil.which`.

#### Копирование

- Добавить обёртки: `copyfileobj`, `copyfile`, `copymode`, `copystat`, `copy`, `copy2`, `copytree`, `ignore_patterns`.
- `copy_file_with_progress` и `copy_file_write_changed_blocks` оставить отдельными «расширенными копиями». Имена, которые лучше отражают смысл:
  - `copy2_with_progress` (для `copy_file_with_progress`)
  - `copy2_write_changed_blocks` (для `copy_file_write_changed_blocks`)
- Имеет смысл переименовать `copy_files` (сейчас имя обещает копирование дерева каталогов) или переписать её как явную обёртку над `shutil.copytree`, чтобы структура действительно сохранялась.

#### Удаление

- Добавить обёртку `rmtree` (тонкая обёртка над `shutil.rmtree`).
- Решить, что делать с `rmdir` и `rm`:
  - Вариант A: оставить `rmdir` как есть и явно задокументировать, что это ручной рекурсивный удалитель.
  - Вариант B (предпочтительный): `rmdir(..., recursive=True)` строить поверх `shutil.rmtree` (безопаснее и ближе к ожиданиям stdlib), а `rm` пусть вызывает `unlink` или `rmtree` по ситуации.

#### Перемещение

- Добавить обёртку `move` (тонкая обёртка над `shutil.move`).
- Переопределить `mv` как удобный алиас, вызывающий `move` (или хотя бы определять переход между FS и делать fallback). Для этого уже есть `same_fs(...)`.

#### Владелец и место на диске

- Добавить обёртку `disk_usage`.
- Выровнять `chown` с `shutil.chown`:
  - либо заменить реализацию прямым вызовом `shutil.chown` и снять ограничение «только Linux»,
  - либо оставить текущий Linux-only хелпер под более явным именем (например `chown_linux`) и добавить новый `chown`, совпадающий с `shutil`.

#### Архивы и размер терминала

- Добавить обёртки на весь API архивов (`make_archive`, `unpack_archive`, `get_*_formats`, `register_*`, `unregister_*`).
- Добавить обёртку `get_terminal_size`.

### План депрекейта (низкий риск)

Если нужно постепенно прийти к именам `shutil`, не ломая пользователей:

- оставить рабочие старые имена (`cp`, `rm`, `mv`, `copy_file`, `copy_files`)
- внутри перенаправить их на новые обёртки, выровненные с `shutil`
- со временем пометить старые и неоднозначные имена как устаревшие в docstring и примерах README

### План тестов

Чтобы обёртки не разъехались со stdlib:

- добавить юнит-тесты, которые на временном каталоге сравнивают поведение обёртки и `shutil` напрямую
  - `copy*` с symlink на платформах, где они есть
  - `copytree` с ignore-паттернами и `dirs_exist_ok`
  - `move` через границу файловых систем переносимо тестировать трудно; минимум — перемещение файла и каталога внутри одной временной FS; имитацию cross-FS в CI (bind-mount / tmpfs) можно добавить позже

---

## Краткая матрица пересечений

### Функции `shutil` без текущего аналога в `important_functions.md`

Их удобно оборачивать первыми: имена не конфликтуют с уже существующими.

- `disk_usage`
- `get_terminal_size`
- API архивов: `make_archive`, `unpack_archive`, `get_archive_formats`, `get_unpack_formats`, `register_archive_format`, `unregister_archive_format`, `register_unpack_format`, `unregister_unpack_format`
- низкоуровневые хелперы копирования: `copyfileobj`, `copyfile`, `copymode`, `copystat`, `copy`, `copy2`, `copytree`, `ignore_patterns`
- удаление и перемещение: `rmtree`, `move`

### Существующие функции `os_script`, которых слияние, скорее всего, затронет

- `copy_files`, `cp`, `copy_file` (семантика и имена)
- `rm`, `rmdir` (поведение рекурсивного удаления)
- `mv` (поведение при переходе между файловыми системами)
- `chown` (поддержка платформ и дополнительные аргументы)
