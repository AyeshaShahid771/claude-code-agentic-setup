# Claude Code agentic setup

A starter repository for running Claude Code with a small context footprint: a lean `CLAUDE.md`, two guard-rail hooks, two on-demand skills and a build log filter.

## Context: before and after

Measured with `claude -p "/context"` on Claude Code 2.1.318, Windows, model `claude-fable-5-1` (1M window), inside this repository. One developer's machine with several plugins and connectors installed, so **your numbers will differ**.

| Category (tokens loaded at start) | A. Everything upfront | B. Deferred MCP and tools | C. B plus project-only config |
|---|---:|---:|---:|
| System prompt | 4.5k | 4.5k | 4.5k |
| System tools | 21.8k | 3.8k | 11.5k |
| MCP tools | 28.8k | 0.7k | 0 |
| MCP server instructions | 0.9k | 0.9k | 0 |
| Custom agents | 3.7k | 3.7k | 0 |
| Memory files (`CLAUDE.md`) | 1.1k | 1.1k | 1.1k |
| Skills (descriptions only) | 10.0k | 10.0k | 2.3k |
| **Active total** | **70.9k** | **24.7k** | **19.4k** |

| Setup | Command |
|---|---|
| A | `ENABLE_TOOL_SEARCH=false claude -p "/context"` |
| B | `claude -p "/context"` (tool search is on by default here) |
| C | `claude -p "/context" --strict-mcp-config --setting-sources project,local --model "claude-fable-5-1[1m]"` |

C skips user settings, so the model is passed explicitly to match A and B. Its built-in system tools rose from 3.8k to 11.5k; the total above includes that.

What this shows:

- **Deferred tools make the biggest difference:** A to B saves 46.2k tokens. Deferred tool definitions load only when Claude searches for them.
- **Unused plugins and connectors cost context:** B to C saves another 5.3k. C turns off *all* MCP servers and user-level plugins, so keep the ones you use.
- **Skills are cheap until used:** each skill here adds about 60 tokens at start. The body of its `SKILL.md` loads only when the skill is triggered.

Rows are rounded as reported, so columns may differ from the total by 0.1k.

### Leanest measured setup: core tools only

Starting at **10.7k active tokens** (from 70.9k in setup A): system prompt 4.4k, system tools 2.9k, memory 1.1k, skills 2.3k.

```bash
claude -p "/context" --strict-mcp-config --setting-sources project,local   --model "claude-fable-5-1[1m]" --tools Read,Edit,Write,Bash,Grep,Glob,Skill
```

This is a trade-off, not a free saving: it loads **no MCP servers** (deferred or otherwise), no user-level plugins and only the listed built-in tools.

## What is inside

```
CLAUDE.md                                   invariants, context rules, pointers
.claude/settings.json                       PreToolUse and PostToolUse hooks
.claude/skills/cpp-unreal-build-loop/       compile-fix loop, loaded on demand
.claude/skills/api-and-db-guardrails/       API and database rules, loaded on demand
docs/rules/                                 plain files, read only when relevant
scripts/guard_tool_use.py                   PreToolUse hook
scripts/filter_build_logs.py                log filter, command wrapper, PostToolUse hook
tests/                                      unit tests and a sample UBT log
```

## Setup

Requirements: Claude Code, Git, and Python 3.9 or newer available as `python`. On Windows, Git for Windows is recommended (hooks run in Git Bash). If your system only has `python3`, change `python` in `.claude/settings.json`, `CLAUDE.md` and the skill.

```bash
git clone https://github.com/AyeshaShahid771/claude-code-agentic-setup.git
cd claude-code-agentic-setup
python -m unittest discover -s tests -v
claude
```

Claude Code asks you to trust the folder before project hooks run. Read the two scripts first: hooks execute on your machine.

To use it in your own project, copy `CLAUDE.md`, `.claude/`, `docs/rules/` and `scripts/` across, then replace the example stack, paths and invariants. Replace `MyGame` with your project name in `CLAUDE.md` and `docs/rules/testing.md`, and set `UE_ROOT` to your Unreal Engine folder. Merge `settings.json` if you already have one.

## How the hooks work

### PreToolUse: `guard_tool_use.py`

- Blocks `Read`, `Grep`, `Glob` and common shell read commands that target `node_modules`, `.git`, `dist`, `Binaries` or `Intermediate`.
- Blocks raw `pytest`, `ctest`, `cmake --build`, `make`, `ninja`, `msbuild` and Unreal build scripts, and tells Claude the filtered command to run instead.

It never auto-approves anything. Allowed calls go through your normal permission prompts.

### Why builds use a wrapper

A `PostToolUse` hook can replace the output of a **successful** tool call, but a failed command fires `PostToolUseFailure`, which cannot replace output. Failed builds are the noisy case, so they run through the filter itself, which keeps the exit code:

```bash
python scripts/filter_build_logs.py --run -- pytest -q
```

The `PostToolUse` hook covers the rest: successful commands whose output looks like a build log.

## Log filter

```bash
python scripts/filter_build_logs.py tests/fixtures/ubt_build.log
```

```
[build-filter] 4 error(s), 1 warning(s) from 19 lines
C:\Proj\Source\MyGame\Weapon.cpp:42: C2065: 'Ammo': undeclared identifier
C:\Proj\Source\MyGame\Weapon.cpp:57: C2027: use of undefined type 'UInventoryComponent'
Door.cpp.obj: LNK2019: unresolved external symbol "public: void __cdecl ADoor::Open(void)" referenced in function main
C:\Proj\Binaries\Win64\UnrealEditor-MyGame.dll: LNK1120: 1 unresolved externals
Total execution time: 48.12 seconds
Result: Failed (OtherCompilationError)
```

- Parses MSVC, UnrealHeaderTool and UBT, GCC and Clang, MSVC and GNU linkers, CMake and pytest.
- Removes duplicate errors, caps the list at 25 (`--max-errors`) and hides warnings (`--warnings` shows them).
- Linker errors have no source line, so they report the object or binary.
- If a command fails and nothing is recognised, it prints the last 30 lines, so the failure is not hidden.
- Output appears when the command finishes, not while it runs.

The sample log is hand-written to resemble UBT output. On a real three-test pytest run, the filtered output was 4 lines instead of 23.

## Limitations

- The guard is a context-hygiene guardrail, **not a security boundary**. Indirect shell commands can get around it. Use [permission deny rules](https://code.claude.com/docs/en/permissions) for files that must never be read.
- Build detection is pattern-based. Add your own tools to `BUILD_PROGRAMS` and `BUILD_COMMAND`.
- Avoid a broad allow rule for `filter_build_logs.py --run`: it can run any command.
- Parsers were tested on sample logs and real pytest output, not on a live Unreal build. The Unreal build and automation test commands have not been run against a real project.

## References

- [Hooks](https://code.claude.com/docs/en/hooks)
- [Skills](https://code.claude.com/docs/en/skills)
- [Memory](https://code.claude.com/docs/en/memory)

## License

[MIT](LICENSE)
