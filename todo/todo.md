
# install

`install` — программа из GNU coreutils, на Linux это `/usr/bin/install`. К установке пакетов она не относится: `apt install` — другая команда.

Она копирует файл или создаёт каталог и в том же вызове ставит владельца, группу и права. В скриптах её используют вместо связки `mkdir`, `chown` и `chmod`.

`install -d -o xxx -g xxx -m 0750 /xxx/xxx`

# выполнение комманд - pipe

добавить поддержку pipe и операций перенаправления ввода вывода `>>`.

`std_in_out_pipe_as_bash_test.py`
`string_process_std_in_out_test.py`

# Единая API для `set/get_file_*_time`

Единая API для `set/get_file_*_time`: выровнять поведение/исключения и документацию у связанных функций (set_file_write_time, возможно get_file_create_time) под текущие правила.

# `set_file_create_time`

`set_file_create_time` Тесты: добавить кейсы для tz-aware/naive, даты до 1601-01-01 (Windows), поведение на не‑Windows (skip/исключение), и явные проверки исключений для каталога/несуществующего файла.


# **`os-sys`** — сторонний пакет в PyPI

**`os-sys`** — сторонний пакет в PyPI, который добавляет декоративные элементы (прогресс-бары, спиннеры в терминале) для консольных скриптов.

Надо посмотреть, что там есть полезного, может быть, мне что-то пригодится, или можно целиком всю весь пакет добавить в зависимости.


# списка физических дисков

- [ ] os_script: реализовать поддержку получения списка физических дисков через `wmic diskdrive` (Windows):
      - вот тут готовый код:
        `D:\heXor\App\heX\autorun_hex\disk_list.py`
        `os_script\todo\disk_list.py`
      - Написать функцию парсинга сырых данных команды
        `wmic diskdrive get deviceid, model, size, serialnumber /format:value`
        в структуру `list[dict]` с полями `DeviceID`, `Model`, `SerialNumber`, `Size`,
        а также рассчитанными `SizeGB` и `SizeStrGB`.
      - Написать функцию верхнего уровня `get_physical_disks_wmic()`, которая вызывает `run`,
        парсит вывод с помощью функции выше и возвращает список дисков.

- [ ] Получение списка дисков в Linux через какую-то утилиту
