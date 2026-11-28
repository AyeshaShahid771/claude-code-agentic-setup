# Project memory

Loaded into every session, so every line costs context. Keep it under 90 lines.
Domain detail belongs in `.claude/skills/` or `docs/rules/`, loaded only when needed.

<!-- Template: replace MyGame and the paths with your project's own. -->

## Stack and layout

- Unreal Engine C++ project. Game code in `Source/`, module rules in `*.Build.cs`
- Config in `Config/`, plugins in `Plugins/`, assets in `Content/` (binary)
- Python is used only for the tooling in `scripts/`

## Commands

Always build through the log filter. A hook blocks the raw build commands.

```bash
# Build the editor target
python scripts/filter_build_logs.py --run -- "$UE_ROOT/Engine/Build/BatchFiles/Build.bat" MyGameEditor Win64 Development -Project="$PWD/MyGame.uproject"

# Test the log filter and hooks
python -m unittest discover -s tests
```

## Hard invariants

Never break these. If a task requires it, stop and ask first.

1. Never edit generated code or build output: `*.generated.h`, `*.gen.cpp`, `Intermediate/`, `Binaries/`.
2. Every `UObject` pointer member is a `UPROPERTY()` (`TObjectPtr<T>` in headers).
3. `*.generated.h` is the last include in its header.
4. Public headers do not include private headers. Prefer forward declarations.
5. No blocking I/O or synchronous asset loads on the game thread.
6. Touch `UObject`s only on the game thread.
7. Renaming a reflected class, property or function needs a Core Redirect.
8. Never edit `.uasset` or `.umap` files as text.
9. A fix is done only when the build or test that failed now passes.

## Context hygiene

- Search before reading. Read the relevant range, not whole large files.
- Never read `node_modules/`, `.git/`, `dist/`, `Binaries/` or `Intermediate/`.
- Search `Source/` and `Plugins/`, not `Content/`, `Saved/` or `DerivedDataCache/`.
- Fix the first error first, then rebuild. Later errors are often fallout.
- Do not paste full logs. Use the filter's `file:line` summary.
- Use a subagent for broad exploration so only its conclusion enters this context.
- Run `/clear` between unrelated tasks, and `/compact` before a long break.
- Turn off MCP servers and plugins this project does not use.

## Load on demand

Do not read these up front. Open one only when its trigger applies.

| When you are...                          | Use                                  |
|------------------------------------------|--------------------------------------|
| Building or fixing C++ / Unreal errors   | skill `cpp-unreal-build-loop`        |
| Changing a backend API, query or migration | skill `api-and-db-guardrails`      |
| Writing or changing tests                | `docs/rules/testing.md`              |
| Preparing a commit or pull request       | `docs/rules/git.md`                  |

## Working agreement

- Make the smallest change that solves the task. No drive-by refactors.
- State what you verified and what you did not.
- Ask before deleting data, rewriting history, pushing or deploying.
