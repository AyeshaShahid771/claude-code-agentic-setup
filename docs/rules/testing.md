# Testing rules

- Reproduce a bug with a failing test before fixing it, when it can be automated.
- Use Unreal Automation Tests for game code. Run the narrowest filter first:

  ```bash
  "$UE_ROOT/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "$PWD/MyGame.uproject" -ExecCmds="Automation RunTests MyGame.;Quit" -unattended -nullrhi -log
  ```

- Search that log for failures instead of reading all of it.
- Tests must not depend on order, the network or the current time.
- Never weaken or skip a test to make it pass without saying so.
