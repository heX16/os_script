## Общая информация

Этот документ описывает абстрактную уязвимость класса **TOCTOU / symlink race** в привилегированных файловых операциях и показывает безопасный шаблон реализации на Python через file-descriptor (FD) API.

## Название уязвимости

- **TOCTOU (Time-of-check to time-of-use)**: состояние объекта проверяется в один момент времени, а используется в другой, и между этими моментами атакующий может подменить объект.
- **Symlink race / link-following race**: атакующий подменяет путь на symlink (или меняет компонент пути) так, чтобы привилегированная операция применилась к произвольной цели.
- Часто встречающиеся классификаторы: **CWE-367 (TOCTOU Race Condition)**, **CWE-59 (Improper Link Resolution Before File Access)**.

## Гипотетический сценарий атаки (служба раз в час)

Предположим, на машине есть root-сервис, который раз в час "чинит права" в некотором каталоге (например, делает рекурсивный `chmod`/`chown`), чтобы пользователям было удобно работать с общим кешем/артефактами.

Типичный небезопасный паттерн выглядит так: процесс под root обходит дерево путей и для каждого найденного пути выполняет отдельную операцию по имени (например, `chmod(path)` или `chown(path)`), основываясь на предварительной проверке типа файла (`is_dir`, `-type f`, `stat()` и т.п.).

Атакующий (локальный пользователь без привилегий), зная что сервис запускается раз в час, может синхронизироваться с этим окном и многократно пытаться выиграть гонку: в момент между проверкой "что это директория/файл в нашем дереве" и моментом фактического `chmod/chown` он заменяет объект на symlink на чувствительный путь (например, `/etc`, `/root/...`, `/var/lib/...`), либо заменяет компонент пути (rename/unlink/create).

Если операция (например, `chmod 0777` для директорий или `chmod a+r` для файлов) применится к цели symlink, последствия могут быть критичными: **повышение привилегий**, **изменение системной конфигурации**, **раскрытие секретов**, **подмена бинарников/юнитов** и т.п.

Важно: даже если обходчик "не следует symlink" во время обхода (например, `find` без `-L` или `os.walk(..., followlinks=False)`), это **не устраняет TOCTOU**, потому что уязвимость возникает из-за передачи *строкового пути* в привилегированную операцию и возможности подменить объект после проверки.

## Почему это происходит (корень проблемы)

Базовая причина в том, что связка "проверили по имени" → "сделали действие по имени" небезопасна в присутствии атакующего, который может модифицировать файловую систему: имя (path) не является стабильной ссылкой на объект, а проверка и использование разнесены по времени.

## Надёжный принцип защиты

Используйте FD-based операции: сначала атомарно откройте объект как inode через `open/openat` с `O_NOFOLLOW` (запрет разыменования symlink) и нужными флагами типа `O_DIRECTORY`, а затем примените изменения через операции по FD (`fchmod`, `fchown`, чтение/копирование через `read/write` по FD и т.д.).

Это даёт важные свойства:

- **Запрет разыменования symlink**: `O_NOFOLLOW` предотвращает "прыжок" на произвольную цель.
- **Устойчивость к подмене имени после открытия**: после `open()` вы держите FD на конкретный inode, дальнейшие rename/unlink не перенаправят операцию на другую цель.
- **Возможность обхода дерева без следования symlink**: безопаснее обходить через `os.fwalk(..., follow_symlinks=False)` и работать через `dir_fd`.

## Пример: безопасная "починка прав" в дереве (Python, FD-based)

Ниже пример функции, которая рекурсивно добавляет биты прав (аналогично `chmod 0777` для директорий и `chmod a+r` для файлов), не следуя symlink и минимизируя TOCTOU-риски за счёт `O_NOFOLLOW` и `fchmod(fd, ...)`.

```python
#!/usr/bin/env python3
from __future__ import annotations

import errno
import os
import stat
from typing import Iterable


def _mode_bits(mode: int) -> int:
    return stat.S_IMODE(mode)


def _fchmod_add_bits(fd: int, add_mask: int) -> None:
    """Add permission bits to the target referenced by fd without dropping existing bits."""
    st = os.fstat(fd)
    os.fchmod(fd, _mode_bits(st.st_mode) | add_mask)


def _open_nofollow_at(dir_fd: int, name: str, *, require_dir: bool) -> int:
    """Open a path relative to dir_fd without following symlinks."""
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW
    if require_dir:
        flags |= os.O_DIRECTORY
    return os.open(name, flags, dir_fd=dir_fd)


def _safe_try_open_nofollow_at(dir_fd: int, name: str, *, require_dir: bool) -> int | None:
    """Best-effort open: return None for common race/symlink cases; re-raise unexpected errors."""
    try:
        return _open_nofollow_at(dir_fd, name, require_dir=require_dir)
    except OSError as e:
        # ELOOP: name is a symlink (O_NOFOLLOW)
        # ENOENT: disappeared between listing and open (race)
        # ENOTDIR: type changed between listing and open (race)
        # EACCES/EPERM: permission issues, keep strict by re-raising
        if e.errno in (errno.ELOOP, errno.ENOENT, errno.ENOTDIR):
            return None
        raise


def _filter_out_symlink_dirs(dir_fd: int, dirnames: list[str]) -> list[str]:
    """Prevent descending into symlinked directories (belt-and-suspenders)."""
    keep: list[str] = []
    for name in dirnames:
        try:
            st = os.lstat(name, dir_fd=dir_fd)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode):
            continue
        keep.append(name)
    return keep


def secure_add_mode_bits_tree(
    root: str,
    *,
    add_dir_bits: int = 0o777,
    add_file_bits: int = 0o444,
    stay_on_same_filesystem: bool = True,
) -> None:
    """Recursively add permission bits under root in a symlink-safe, FD-based way.

    This function is intended for privileged maintenance jobs (e.g. running as root).
    It never follows symlinks and applies chmod via fds to reduce TOCTOU exposure.
    """
    root_st = os.stat(root)
    root_dev = root_st.st_dev

    for dirpath, dirnames, filenames, dir_fd in os.fwalk(root, topdown=True, follow_symlinks=False):
        try:
            if stay_on_same_filesystem and os.fstat(dir_fd).st_dev != root_dev:
                dirnames[:] = []
                continue

            # Fix permissions on the directory itself via its fd.
            _fchmod_add_bits(dir_fd, add_dir_bits)

            # Avoid descending into symlinked dirs even if they appear in listings.
            dirnames[:] = _filter_out_symlink_dirs(dir_fd, dirnames)

            # Fix regular files via openat(..., O_NOFOLLOW) + fchmod().
            for name in filenames:
                fd = _safe_try_open_nofollow_at(dir_fd, name, require_dir=False)
                if fd is None:
                    continue
                try:
                    st = os.fstat(fd)
                    if stat.S_ISREG(st.st_mode):
                        _fchmod_add_bits(fd, add_file_bits)
                finally:
                    os.close(fd)
        finally:
            os.close(dir_fd)


def main(argv: Iterable[str]) -> int:
    args = list(argv)
    if len(args) != 2:
        print(f'Usage: {args[0]} <root-path>', file=os.sys.stderr)
        return 2
    secure_add_mode_bits_tree(args[1])
    return 0


if __name__ == '__main__':
    raise SystemExit(main(os.sys.argv))
```

## Практические замечания

- Этот пример намеренно "best effort" на гонках: если файл исчез или оказался symlink (`ELOOP`/`ENOENT`), он пропускается; неожиданные ошибки пробрасываются, чтобы maintenance-задача не молча скрывала проблемы.
- Для рекурсивных файловых операций аналогичный принцип применим к копированию/перезаписи: открывайте исходник и цель через `openat` (и по возможности `O_NOFOLLOW`, `O_EXCL`, `O_CREAT`) и выполняйте работу через FD, а не через повторяющиеся операции по строковым путям.
- Если нужно обеспечить строгий "не уйти на другую FS" режим, используйте `stay_on_same_filesystem=True` (аналог `find -xdev`).

