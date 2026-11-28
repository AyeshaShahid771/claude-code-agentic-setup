---
name: cpp-unreal-build-loop
description: Compile-fix loop for C++ and Unreal Engine. Use when building the project, or fixing compiler, linker, UnrealHeaderTool or UnrealBuildTool errors.
---

# C++ / Unreal build loop

## Loop

1. Build through the filter:

   ```bash
   python scripts/filter_build_logs.py --run -- "$UE_ROOT/Engine/Build/BatchFiles/Build.bat" <Target> Win64 Development -Project="$PWD/<Game>.uproject"
   ```

2. Take the **first** error. Read about 30 lines around its `file:line`.
3. Fix the cause, not the symptom. Rebuild.
4. Repeat until the exit code is 0. Stop and report if the same error survives two fixes.

## Common causes

| Error | Check first |
|-------|-------------|
| `C2065` / `C2027` undeclared or undefined type | Missing include in the `.cpp`; forward declaration used as a full type |
| `C1083` cannot open include file | Module missing from `*.Build.cs` dependencies |
| `LNK2019` / `LNK2001` unresolved external | Missing module dependency, missing `<MODULE>_API`, or declared but not defined |
| UHT: error before compile starts | `*.generated.h` must be the last include; check `UCLASS` / `UPROPERTY` syntax |
| Unity build only failures | A file relies on another file's include; add it explicitly |
| Crash on a stale or collected object | Pointer member missing `UPROPERTY()`; delegate still bound after destruction |

## Rules

- Never edit anything in `Intermediate/` or `Binaries/`.
- Header or reflection changes need a full build, not Live Coding.
- Do not add a module dependency to silence an error without saying why.
- Delete build folders only after asking.
