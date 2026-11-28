#!/usr/bin/env python3
"""Compact noisy C++ / Unreal Build Tool / pytest logs into file:line errors.

Usage:
  filter_build_logs.py build.log              summarise a saved log
  some-build 2>&1 | filter_build_logs.py      summarise stdin
  filter_build_logs.py --run -- pytest -q     run a command, summarise, keep its exit code
  filter_build_logs.py --hook                 Claude Code PostToolUse hook (JSON on stdin)

Standard library only.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass

MAX_ERRORS = 25
MAX_MESSAGE = 220
FALLBACK_TAIL = 30

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# MSBuild "3>" and UBT/Ninja "[12/40]" progress prefixes.
PREFIX = re.compile(r"^\s*(?:\d+>)?\s*(?:\[\d+/\d+\]\s*)?")

# MSVC and Unreal Header Tool: path(12,5): error C2065: message
MSVC = re.compile(
    r"^(?P<file>(?:[A-Za-z]:)?[^:(]*[^:(\s])\((?P<line>\d+)(?:,(?P<col>\d+))?(?:-\d+)?\)\s*:\s*"
    r"(?P<sev>fatal error|error|warning)(?:\s+(?P<code>[A-Z]+\d+))?\s*:\s*(?P<msg>.*)$",
    re.IGNORECASE,
)
# GCC and Clang: path:12:5: error: message
GCC = re.compile(
    r"^(?P<file>(?:[A-Za-z]:)?[^:]+):(?P<line>\d+):(?:(?P<col>\d+):)?\s*"
    r"(?P<sev>fatal error|error|warning):\s*(?P<msg>.*)$"
)
# MSVC linker: Foo.obj : error LNK2019: message
LINKER = re.compile(
    r"^(?P<file>.+?)\s*:\s*(?P<sev>fatal error|error|warning)\s+(?P<code>LNK\d+)\s*:\s*(?P<msg>.*)$"
)
GNU_LINKER = re.compile(
    r"^(?P<file>.+?):(?:(?P<line>\d+):|\([^)]*\):)?\s*(?P<msg>(?:undefined reference to|multiple definition of).*)$"
)
CMAKE = re.compile(r"^CMake Error at (?P<file>.+?):(?P<line>\d+)")
# Tool-level failures with no source location.
GENERIC = re.compile(r"^(?:UnrealBuildTool\s*:\s*)?(?P<sev>ERROR|error|fatal error):\s*(?P<msg>\S.*)$")

PYTEST_SECTION = re.compile(r"^_{3,} (?P<name>.+?) _{3,}$")
PYTEST_E = re.compile(r"^E\s+(?P<msg>.*)$")
PYTEST_LOC = re.compile(r"^(?P<file>(?:[A-Za-z]:)?[^:\s][^:]*\.py):(?P<line>\d+):(?:\s*(?P<exc>.*))?$")
PYTEST_SUMMARY = re.compile(r"^(?P<kind>FAILED|ERROR) (?P<node>\S+\.py(?:::.+?)?)(?: - (?P<msg>.*))?$")
RESULT = re.compile(
    r"^(?:=+ .*(?:passed|failed|error).* in [\d.]+s.*=+"
    r"|\d+ (?:passed|failed)\b.* in [\d.]+s.*"
    r"|Result: (?:Succeeded|Failed).*"
    r"|BUILD (?:SUCCESSFUL|FAILED).*"
    r"|Build (?:succeeded|FAILED)\.?"
    r"|Total (?:execution )?time.*"
    r"|ninja: build stopped.*"
    r"|\d+% tests passed.*)$"
)


@dataclass(frozen=True)
class Diagnostic:
    severity: str
    file: str
    line: str
    message: str

    def render(self) -> str:
        where = f"{self.file}:{self.line}" if self.line else self.file
        msg = self.message
        if len(msg) > MAX_MESSAGE:
            msg = msg[: MAX_MESSAGE - 3] + "..."
        return f"{where}: {msg}" if where else msg


def parse(text: str):
    """Return (diagnostics, result_lines)."""
    found, results = [], []
    test_name, e_lines = None, []
    located_tests = set()

    def add(severity, file, line, message):
        severity = "warning" if severity.lower() == "warning" else "error"
        found.append(Diagnostic(severity, (file or "").strip(), line or "", message.strip()))

    for raw in text.splitlines():
        line = ANSI.sub("", raw).rstrip()
        stripped = PREFIX.sub("", line, count=1)
        if not stripped:
            continue

        if RESULT.match(stripped):
            results.append(stripped.strip("= "))
            test_name, e_lines = None, []
            continue

        m = PYTEST_SECTION.match(line)
        if m:
            test_name, e_lines = m["name"], []
            continue

        m = PYTEST_E.match(line)
        if m:
            e_lines.append(m["msg"].strip())
            continue

        # A location closes the current pytest traceback.
        m = PYTEST_LOC.match(line)
        if m and (e_lines or (test_name and m["exc"])):
            parts = [p for p in (e_lines[:2] or [m["exc"]]) if p]
            label = f"[{test_name}] " if test_name else ""
            add("error", m["file"], m["line"], label + " | ".join(parts))
            if test_name:
                located_tests.add(test_name.split()[-1])
            e_lines = []
            continue

        m = PYTEST_SUMMARY.match(line)
        if m:
            file, _, test = m["node"].partition("::")
            dotted = test.replace("::", ".")
            # Skip summary lines already reported with an exact line number.
            if dotted and dotted in located_tests:
                continue
            if not dotted and any(d.file == file for d in found):
                continue
            add("error", file, "", " ".join(filter(None, [test, m["msg"]])) or m["kind"])
            continue

        m = CMAKE.match(stripped)
        if m:
            add("error", m["file"], m["line"], "CMake Error (see log for details)")
            continue

        m = MSVC.match(stripped) or GCC.match(stripped) or LINKER.match(stripped)
        if m:
            g = m.groupdict()
            code = f"{g['code']}: " if g.get("code") else ""
            add(g["sev"], g["file"], g.get("line"), code + g["msg"])
            continue

        m = GNU_LINKER.match(stripped)
        if m:
            add("error", m["file"], m["line"], m["msg"])
            continue

        m = GENERIC.match(stripped)
        if m:
            add("error", "", "", m["msg"])

    return list(dict.fromkeys(found)), list(dict.fromkeys(results))


def summarise(text: str, exit_code=None, show_warnings=False, max_errors=MAX_ERRORS) -> str:
    diagnostics, results = parse(text)
    errors = [d for d in diagnostics if d.severity == "error"]
    warnings = [d for d in diagnostics if d.severity == "warning"]
    status = "" if exit_code is None else f" | exit {exit_code}"
    total = len(text.splitlines())
    out = [f"[build-filter] {len(errors)} error(s), {len(warnings)} warning(s) from {total} lines{status}"]

    out += [d.render() for d in errors[:max_errors]]
    if len(errors) > max_errors:
        out.append(f"... {len(errors) - max_errors} more error(s); fix the ones above first")
    if show_warnings:
        out += [f"warning: {d.render()}" for d in warnings[:max_errors]]

    # Never hide a failure we could not parse.
    failed = exit_code not in (None, 0)
    unparsed = not errors and (failed or (exit_code is None and not results and not warnings))
    if unparsed and total:
        out.append(f"No recognised errors. Last {min(total, FALLBACK_TAIL)} lines:")
        out += [ANSI.sub("", l)[:MAX_MESSAGE] for l in text.splitlines()[-FALLBACK_TAIL:]]
    out += results[-3:]
    return "\n".join(out)


BUILD_COMMAND = re.compile(
    r"(?:\bpytest\b|\bctest\b|\bmsbuild\b|\bninja\b|\bmake\b|cmake\s+--build|Build\.(?:bat|sh)\b"
    r"|RunUBT|UnrealBuildTool|RunUAT)",
    re.IGNORECASE,
)


def hook(payload: dict):
    """Return PostToolUse JSON replacing noisy build output, or None to leave it alone."""
    command = payload.get("tool_input", {}).get("command", "")
    response = payload.get("tool_response")
    if not isinstance(response, dict) or not BUILD_COMMAND.search(command):
        return None
    if "filter_build_logs" in command:  # already filtered by --run
        return None
    text = "\n".join(filter(None, [response.get("stdout"), response.get("stderr")]))
    diagnostics, results = parse(text)
    if not diagnostics and not results:  # not a build log after all
        return None
    compact = summarise(text)
    if len(compact) >= len(text):
        return None
    return {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            # Must keep the tool's own output shape or Claude Code ignores it.
            "updatedToolOutput": {**response, "stdout": compact, "stderr": ""},
        }
    }


def run(command, show_warnings, max_errors) -> int:
    program = shutil.which(command[0])
    if program:
        argv = [program, *command[1:]]
    elif command[0] == "pytest":  # installed, but its script folder is not on PATH
        argv = [sys.executable, "-m", *command]
    else:
        argv = command
    try:
        proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as exc:
        print(f"[build-filter] could not run {command[0]}: {exc}")
        return 127
    text = proc.stdout.decode("utf-8", errors="replace")
    print(summarise(text, proc.returncode, show_warnings, max_errors))
    return proc.returncode


def main(argv=None) -> int:
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        split = argv.index("--")
        argv, command = argv[:split], argv[split + 1 :]

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logfile", nargs="?", help="log to read (default: stdin)")
    ap.add_argument("--run", action="store_true", help="run the command given after --")
    ap.add_argument("--hook", action="store_true", help="act as a PostToolUse hook")
    ap.add_argument("--warnings", action="store_true", help="list warnings too")
    ap.add_argument("--max-errors", type=int, default=MAX_ERRORS)
    args = ap.parse_args(argv)

    if args.hook:
        try:
            result = hook(json.load(sys.stdin))
        except (ValueError, AttributeError, TypeError) as exc:
            print(f"filter_build_logs hook: {exc}", file=sys.stderr)
            return 0  # never break the session over log filtering
        if result:
            print(json.dumps(result))
        return 0
    if args.run:
        if not command:
            ap.error("--run needs a command after --")
        return run(command, args.warnings, args.max_errors)

    if args.logfile:
        with open(args.logfile, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    else:
        text = sys.stdin.read()
    print(summarise(text, show_warnings=args.warnings, max_errors=args.max_errors))
    return 1 if any(d.severity == "error" for d in parse(text)[0]) else 0


if __name__ == "__main__":
    sys.exit(main())
