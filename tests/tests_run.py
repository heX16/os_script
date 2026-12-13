import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from os_script import *


class TestRunCommand(unittest.TestCase):
    """`run(...)`"""

    def test_string_pipe(self):
        command = (
            f'{sys.executable} -c "print(\'b\'); print(\'a\')" | '
            f'{sys.executable} -c "import sys; print(\'\'.join(sorted(sys.stdin.read().splitlines())))"'
        )
        result = run(command, print_stdout=False, return_stdout=True, raise_exception=True)
        self.assertIsInstance(result, RunOk)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.read(), 'ab\n')

    def test_path_argument_with_spaces(self):
        path = Path('/tmp/dir with spaces')
        code = 'import sys; print(sys.argv[1])'
        result = run(
            [sys.executable, '-c', code, path],
            print_stdout=False,
            return_stdout=True,
            raise_exception=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.read(), f'{path}\n')
        self.assertEqual(result.args[3], str(path))

    def test_literal_shell_metacharacters(self):
        code = 'import sys; print("\\n".join(sys.argv[1:]))'
        arguments = ['$HOME', '*', ';']
        result = run(
            [sys.executable, '-c', code, *arguments],
            print_stdout=False,
            return_stdout=True,
            raise_exception=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.read(), '$HOME\n*\n;\n')

    def test_int_float_bool_arguments(self):
        code = 'import sys; print("\\n".join(sys.argv[1:]))'
        result = run(
            [sys.executable, '-c', code, 123, 1.5, False, True, '$HOME'],
            print_stdout=False,
            return_stdout=True,
            raise_exception=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.read(), '123\n1.5\nFalse\nTrue\n$HOME\n')
        self.assertEqual(result.args[3:], ['123', '1.5', 'False', 'True', '$HOME'])

    def test_empty_argument_list(self):
        with self.assertRaises(ValueError):
            run([])
        with self.assertRaises(ValueError):
            run(())

    def test_ensure_unique_uses_program_name(self):
        with patch('os_script.os_script.proc_present', return_value=True) as present:
            result = run(['/usr/bin/sleep', '10'], ensure_unique=True)
        present.assert_called_once_with('sleep')
        self.assertIsInstance(result, RunFailProcessPresent)
        self.assertEqual(result.args, ['/usr/bin/sleep', '10'])

    def test_print_and_return_are_mutually_exclusive(self):
        with self.assertRaises(ValueError):
            run([sys.executable, '-c', 'print("nope")'], print_stdout=True, return_stdout=True)
        with self.assertRaises(ValueError):
            run([sys.executable, '-c', 'print("nope")'], print_stderr=True, return_stderr=True)

    def test_return_stderr(self):
        result = run(
            [sys.executable, '-c', 'import sys; sys.stderr.write("err-text\\n")'],
            print_stderr=False,
            return_stderr=True,
            raise_exception=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIsNone(result.stdout)
        self.assertEqual(result.stderr.read(), 'err-text\n')

    def test_stdin_text_is_returned_on_stdout(self):
        result = run(
            [sys.executable, '-c', 'import sys; print(sys.stdin.read(), end="")'],
            print_stdout=False,
            return_stdout=True,
            stdin_text='piped-in\n',
            raise_exception=True,
        )
        self.assertEqual(result.stdout.read(), 'piped-in\n')

    def test_background_return_stdout_is_pipe(self):
        process = run(
            [sys.executable, '-c', 'print("hi")'],
            print_stdout=False,
            return_stdout=True,
            background=True,
            raise_exception=True,
        )
        self.assertIsInstance(process, subprocess.Popen)
        self.assertEqual(process.stdout.read(), 'hi\n')
        process.stdout.close()
        process.wait()
        self.assertEqual(process.returncode, 0)

    def test_default_prints_stdout(self):
        completed = _run_snippet(
            'from os_script import run\n'
            'import sys\n'
            'run([sys.executable, "-c", "print(\'hello-stdout\')"])\n'
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn('hello-stdout', completed.stdout)
        self.assertNotIn('hello-stdout', completed.stderr)

    def test_return_stdout_is_not_printed(self):
        completed = _run_snippet(
            'from os_script import run\n'
            'import sys\n'
            'result = run([sys.executable, "-c", "print(\'hello-stdout\')"], '
            'print_stdout=False, return_stdout=True)\n'
            'if result.stdout.read() != "hello-stdout\\n":\n'
            '    raise SystemExit("missing returned stdout")\n'
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertNotIn('hello-stdout', completed.stdout)
        self.assertNotIn('hello-stdout', completed.stderr)

    def test_discard_output_is_silent(self):
        completed = _run_snippet(
            'from os_script import run\n'
            'import sys\n'
            'result = run(\n'
            '    [sys.executable, "-c", "import sys; print(\'out-text\'); print(\'err-text\', file=sys.stderr)"],\n'
            '    print_stdout=False,\n'
            '    print_stderr=False,\n'
            ')\n'
            'if result.stdout is not None or result.stderr is not None:\n'
            '    raise SystemExit("streams were kept")\n'
            'if result.returncode != 0:\n'
            '    raise SystemExit(result.returncode)\n'
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertNotIn('out-text', completed.stdout)
        self.assertNotIn('out-text', completed.stderr)
        self.assertNotIn('err-text', completed.stdout)
        self.assertNotIn('err-text', completed.stderr)


def _run_snippet(code: str) -> subprocess.CompletedProcess:
    repo_root = Path(__file__).resolve().parents[1]
    return subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True,
        text=True,
        cwd=repo_root,
    )


class TestWhich(unittest.TestCase):
    """`which(...)`"""

    def test_absolute_executable(self):
        self.assertEqual(which(sys.executable), Path(sys.executable))

    def test_missing_command(self):
        self.assertIsNone(which('os_script_no_such_command_xyz'))

    def test_custom_path_and_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / 'hello-cmd'
            executable.write_text('#!/bin/sh\n')
            executable.chmod(0o644)
            self.assertIsNone(which('hello-cmd', path=directory))
            self.assertEqual(which('hello-cmd', path=directory, mode=os.F_OK), executable)
            executable.chmod(0o755)
            self.assertEqual(which('hello-cmd', path=directory), executable)

    def test_unknown_keyword_is_passed_through(self):
        with self.assertRaises(TypeError):
            which(sys.executable, not_a_shutil_parameter=True)
