import os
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
        result = run(command, capture_output=True, raise_exception=True)
        self.assertIsInstance(result, RunOk)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.read(), 'ab\n')

    def test_path_argument_with_spaces(self):
        path = Path('/tmp/dir with spaces')
        code = 'import sys; print(sys.argv[1])'
        result = run(
            [sys.executable, '-c', code, path],
            capture_output=True,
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
            capture_output=True,
            raise_exception=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.read(), '$HOME\n*\n;\n')

    def test_int_float_bool_arguments(self):
        code = 'import sys; print("\\n".join(sys.argv[1:]))'
        result = run(
            [sys.executable, '-c', code, 123, 1.5, False, True, '$HOME'],
            capture_output=True,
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
