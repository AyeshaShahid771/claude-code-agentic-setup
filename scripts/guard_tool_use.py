#!/usr/bin/env python3
"""Claude Code PreToolUse hook.

Blocks (exit 2, reason on stderr):
  1. reads, searches and listings inside heavy folders;
  2. raw build/test commands, which must go through filter_build_logs.py --run.

This keeps context clean. It is a guardrail against accidents, not a security
boundary: a determined shell command can get around it. Use permission deny
rules for anything that must never be read.
"""
import json
import os
import re
import shlex
import sys

HEAVY = {"node_modules", ".git", "dist", "binaries", "intermediate"}
READERS = {
    "cat", "head", "tail", "less", "more", "ls", "dir", "find", "grep", "egrep", "rg",
    "tree", "sed", "awk", "wc", "du", "cd", "type", "get-content", "gc", "get-childitem",
    "gci", "select-string", "sls", "set-location",
}
EXCLUDE_FLAGS = {"-not", "!", "--exclude", "--exclude-dir", "--ignore", "-i", "-exclude", "-prune"}
BUILD_PROGRAMS = {"pytest", "ctest", "msbuild", "ninja", "make", "build.bat", "build.sh", "runubt.bat",
                  "runubt.sh", "unrealbuildtool", "runuat.bat", "runuat.sh"}
WRAPPER = "python scripts/filter_build_logs.py --run -- "


def heavy_part(path: str, root: str):
    """Return the heavy folder named in path, ignoring folders above the project."""
    norm = path.replace("\\", "/").strip("\"'")
    base = root.replace("\\", "/").rstrip("/")
    if base and norm.lower().startswith(base.lower() + "/"):
        norm = norm[len(base) + 1 :]
    return next((p for p in norm.split("/") if p.lower() in HEAVY), None)


def segments(command: str):
    """Split a shell line into simple commands, each a list of tokens."""
    lex = shlex.shlex(command.replace("\n", " ; "), posix=False, punctuation_chars=";&|")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        tokens = list(lex)
    except ValueError:  # unbalanced quotes
        tokens = command.split()
    current = []
    for token in tokens:
        if token and set(token) <= set(";&|"):
            if current:
                yield current
            current = []
        else:
            current.append(token.strip("\"'"))
    if current:
        yield current


def program_of(tokens):
    """Return (program name, remaining args), skipping VAR=value prefixes."""
    i = 0
    while i < len(tokens) and (re.match(r"^\w+=", tokens[i]) or tokens[i] in ("&", "call")):
        i += 1
    if i == len(tokens):
        return "", []
    name = tokens[i].replace("\\", "/").rsplit("/", 1)[-1].lower()
    return re.sub(r"\.exe$", "", name), tokens[i + 1 :]


def check_command(command: str, root: str):
    for tokens in segments(command):
        program, args = program_of(tokens)

        if program in READERS:
            previous = ""
            for arg in args:
                # Excluding a heavy folder is fine; reading it is not.
                excluded = previous.lower() in EXCLUDE_FLAGS | {"-path"} or arg.startswith(("!", "--exclude", "--glob=!"))
                part = None if excluded else heavy_part(arg, root)
                if part:
                    return f"'{part}' is a heavy folder. Search source folders instead."
                previous = arg

        is_pytest = program in ("python", "python3", "py") and args[:2] == ["-m", "pytest"]
        is_cmake = program == "cmake" and "--build" in args
        if program in BUILD_PROGRAMS or is_pytest or is_cmake:
            if not {"--version", "--help"} & set(args):
                return f"Run builds and tests through the log filter: {WRAPPER}{' '.join(tokens)}"
    return None


def check(payload: dict):
    """Return a block reason, or None to let the normal permission flow continue."""
    tool = payload.get("tool_name", "")
    data = payload.get("tool_input", {})
    root = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd", "")

    if tool in ("Bash", "PowerShell"):
        return check_command(data.get("command", ""), root)

    keys = {"Read": ["file_path"], "Grep": ["path", "glob"], "Glob": ["path", "pattern"]}.get(tool, [])
    for key in keys:
        value = data.get(key) or ""
        if value.startswith("!"):
            continue
        part = heavy_part(value, root)
        if part:
            return f"'{part}' is a heavy folder. Search source folders instead."
    return None


def main() -> int:
    try:
        reason = check(json.load(sys.stdin))
    except (ValueError, AttributeError, TypeError) as exc:
        print(f"guard_tool_use hook: {exc}", file=sys.stderr)
        return 1  # non-blocking error: report it, do not stall the session
    if reason:
        print(f"Blocked: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
