"""Run with: python -m unittest discover -s tests -v"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import filter_build_logs as logs  # noqa: E402
import guard_tool_use as guard  # noqa: E402

UBT = (ROOT / "tests" / "fixtures" / "ubt_build.log").read_text(encoding="utf-8")
FILTER = str(ROOT / "scripts" / "filter_build_logs.py")

# Produces genuine pytest output when pytest is installed.
PYTEST_LOG = """\
============================= test session starts =============================
collected 3 items

tests/test_cart.py F.F                                                   [100%]

================================== FAILURES ===================================
_________________________________ test_total __________________________________

    def test_total():
>       assert total([1, 2]) == 4
E       assert 3 == 4
E        +  where 3 = total([1, 2])

tests/test_cart.py:7: AssertionError
______________________________ TestCart.test_key ______________________________

    def test_key(self):
>       {}["sku"]
E       KeyError: 'sku'

tests/test_cart.py:15: KeyError
=========================== short test summary info ===========================
FAILED tests/test_cart.py::test_total - assert 3 == 4
FAILED tests/test_cart.py::TestCart::test_key - KeyError: 'sku'
========================= 2 failed, 1 passed in 0.05s =========================
"""


class FilterTests(unittest.TestCase):
    def test_unreal_errors_keep_file_and_line(self):
        out = logs.summarise(UBT)
        self.assertIn("4 error(s), 1 warning(s)", out)
        self.assertIn(r"C:\Proj\Source\MyGame\Weapon.cpp:42: C2065", out)
        self.assertIn(r"C:\Proj\Source\MyGame\Weapon.cpp:57: C2027", out)
        self.assertIn("LNK2019", out)
        self.assertIn("LNK1120", out)
        self.assertIn("Result: Failed", out)
        self.assertNotIn("Compile [x64]", out)
        self.assertNotIn("C4996", out)

    def test_warnings_on_request(self):
        self.assertIn("C4996", logs.summarise(UBT, show_warnings=True))

    def test_gcc_clang_and_gnu_linker(self):
        text = (
            "/src/a.cpp:10:3: error: 'x' was not declared in this scope\n"
            "/src/a.cpp:10:3: note: suggested alternative\n"
            "C:/src/b.cpp:4:1: fatal error: missing.h: No such file or directory\n"
            "main.cpp:(.text+0x5): undefined reference to `run()'\n"
        )
        out = logs.summarise(text)
        self.assertIn("3 error(s)", out)
        self.assertIn("/src/a.cpp:10:", out)
        self.assertIn("C:/src/b.cpp:4:", out)
        self.assertIn("undefined reference", out)

    def test_pytest_reports_each_failure_once(self):
        out = logs.summarise(PYTEST_LOG)
        self.assertIn("2 error(s)", out)
        self.assertIn("tests/test_cart.py:7: [test_total] assert 3 == 4", out)
        self.assertIn("tests/test_cart.py:15: [TestCart.test_key] KeyError: 'sku'", out)
        self.assertIn("2 failed, 1 passed", out)

    def test_unparsed_failure_keeps_tail(self):
        out = logs.summarise("step one\nsegmentation fault\n", exit_code=139)
        self.assertIn("segmentation fault", out)

    def test_error_cap(self):
        text = "".join(f"a.cpp:{i}:1: error: bad\n" for i in range(1, 41))
        self.assertIn("15 more error(s)", logs.summarise(text))

    def test_run_preserves_exit_code(self):
        child = "import sys; print('a.cpp:3:1: error: boom'); sys.exit(3)"
        proc = subprocess.run(
            [sys.executable, FILTER, "--run", "--", sys.executable, "-c", child],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 3)
        self.assertIn("a.cpp:3: boom", proc.stdout)

    def test_pytest_runs_when_not_on_path(self):
        done = subprocess.CompletedProcess([], 0, b"1 passed in 0.01s")
        with mock.patch.object(logs.shutil, "which", return_value=None):
            with mock.patch.object(logs.subprocess, "run", return_value=done) as fake:
                with contextlib.redirect_stdout(io.StringIO()):
                    logs.run(["pytest", "-q"], False, 25)
        self.assertEqual(fake.call_args.args[0], [sys.executable, "-m", "pytest", "-q"])

    def test_reads_log_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "build.log")
            Path(path).write_text(UBT, encoding="utf-8")
            proc = subprocess.run([sys.executable, FILTER, path], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("4 error(s)", proc.stdout)

    def test_hook_replaces_build_output_only(self):
        response = {"stdout": UBT, "stderr": "", "interrupted": False, "isImage": False}
        payload = {"tool_input": {"command": "./Build.bat MyGameEditor"}, "tool_response": response}
        proc = subprocess.run(
            [sys.executable, FILTER, "--hook"], input=json.dumps(payload), capture_output=True, text=True
        )
        new = json.loads(proc.stdout)["hookSpecificOutput"]["updatedToolOutput"]
        self.assertEqual(set(new), set(response))
        self.assertLess(len(new["stdout"]), len(UBT))
        payload["tool_input"]["command"] = "cat notes.txt"
        self.assertIsNone(logs.hook(payload))


class GuardTests(unittest.TestCase):
    def check(self, tool, **tool_input):
        return guard.check({"tool_name": tool, "tool_input": tool_input, "cwd": "/work/proj"})

    def setUp(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)

    def test_blocks_heavy_reads(self):
        self.assertTrue(self.check("Read", file_path="/work/proj/node_modules/x/index.js"))
        self.assertTrue(self.check("Read", file_path=r"C:\p\Intermediate\Build\a.gen.cpp"))
        self.assertTrue(self.check("Grep", pattern="x", path="Binaries"))
        self.assertTrue(self.check("Glob", pattern="dist/**/*.js"))
        self.assertTrue(self.check("Bash", command="cd src && cat ../.git/config"))
        self.assertTrue(self.check("PowerShell", command=r"Get-ChildItem .\Binaries\Win64"))

    def test_allows_normal_work(self):
        self.assertIsNone(self.check("Read", file_path="/work/proj/.gitignore"))
        self.assertIsNone(self.check("Read", file_path="/work/proj/.github/workflows/ci.yml"))
        self.assertIsNone(self.check("Grep", pattern="node_modules", path="Source"))
        self.assertIsNone(self.check("Bash", command="git status"))
        self.assertIsNone(self.check("Bash", command="rg foo --glob '!dist/**'"))
        self.assertIsNone(self.check("Bash", command="grep -r foo . --exclude-dir=node_modules"))
        self.assertIsNone(self.check("Bash", command="find . -not -path './node_modules/*'"))
        self.assertIsNone(self.check("Bash", command="pytest --version"))
        self.assertIsNone(self.check("Bash", command="git commit -m 'make it work'"))

    def test_folders_above_the_project_are_ignored(self):
        payload = {"tool_name": "Read", "tool_input": {"file_path": "/home/dist/proj/a.py"}, "cwd": "/home/dist/proj"}
        self.assertIsNone(guard.check(payload))

    def test_raw_builds_must_use_the_filter(self):
        for command in ("pytest -q", "python -m pytest", "cmake --build out", "cd x && make -j8",
                        '"C:/UE/Engine/Build/BatchFiles/Build.bat" Game Win64 Development'):
            self.assertIn("filter_build_logs", self.check("Bash", command=command) or "", command)
        self.assertIsNone(self.check("Bash", command="python scripts/filter_build_logs.py --run -- pytest -q"))

    def test_hook_exit_codes(self):
        script = str(ROOT / "scripts" / "guard_tool_use.py")
        for path, code in (("node_modules/a.js", 2), ("src/a.js", 0)):
            payload = json.dumps({"tool_name": "Read", "tool_input": {"file_path": path}})
            proc = subprocess.run([sys.executable, script], input=payload, capture_output=True, text=True)
            self.assertEqual(proc.returncode, code)


if __name__ == "__main__":
    unittest.main()
