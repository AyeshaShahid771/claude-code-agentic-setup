# Project memory

Loaded into every session, so every line costs context. Keep it under 90 lines.
Domain detail belongs in `.claude/skills/` or `docs/rules/`, loaded only when needed.

<!-- Template: replace the stack, paths and invariants with your project's own. -->

## Stack and layout

- C++ (Unreal Engine) game code in `Source/`
- Python services and tooling in `services/` and `scripts/`
- Tests in `tests/`

## Commands

Always build and test through the log filter. A hook blocks the raw commands.

```bash
python scripts/filter_build_logs.py --run -- pytest -q
python scripts/filter_build_logs.py --run -- "$UE_ROOT/Engine/Build/BatchFiles/Build.bat" MyGameEditor Win64 Development -Project="$PWD/MyGame.uproject"
```

## Hard invariants

Never break these. If a task requires it, stop and ask first.

1. Never edit generated code: `*.generated.h`, `*.gen.cpp`, `Intermediate/`, `Binaries/`, `dist/`.
2. Every `UObject` pointer member is a `UPROPERTY()` (`TObjectPtr<T>` in headers).
3. Public headers do not include private headers. Prefer forward declarations.
4. No blocking I/O or synchronous asset loads on the game thread.
5. Database schema changes go through a new migration. Applied migrations are immutable.
6. All SQL is parameterised. No string-built queries.
7. Public API changes are additive; breaking changes need a new version.
8. No secrets in code, logs, fixtures or commits.
9. A fix is done only when the build or test that failed now passes.

## Context hygiene

- Search before reading. Read the relevant range, not whole large files.
- Never read `node_modules/`, `.git/`, `dist/`, `Binaries/` or `Intermediate/`.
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
| Changing an API, query or migration      | skill `api-and-db-guardrails`        |
| Writing or changing tests                | `docs/rules/testing.md`              |
| Preparing a commit or pull request       | `docs/rules/git.md`                  |

## Working agreement

- Make the smallest change that solves the task. No drive-by refactors.
- State what you verified and what you did not.
- Ask before deleting data, rewriting history, pushing or deploying.
