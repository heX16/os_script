# os_script

Library for operation system scripting in Python.

- Run shell commands via `run()` or multi-line `run_commands()`. Stdout and stderr are printed by default. Pass `return_stdout` or `return_stderr` to keep a stream on the result instead.
- File helpers: find/list, read/write content, copy/move/remove, timestamps.
- Process helpers (via `psutil`).
- Datetime formatting/parsing and small config/text utilities.

## Install

PyPI: [https://pypi.org/project/os-script/](https://pypi.org/project/os-script/)

```bash
pip install os-script
```

## Quick example

```python
from os_script import *

result = run('python --version', print_stdout=False, return_stdout=True)
print(result.stdout.getvalue().strip())

for path in find('.', '*.py', recursively=True):
    print(path)

run('echo hello')

# Multiple commands, one per line
run_commands('''
mkdir -p /tmp/os_script_demo
python --version > /tmp/os_script_demo/tmpfile.txt
ls /tmp/os_script_demo
rm /tmp/os_script_demo/tmpfile.txt
''')


```
