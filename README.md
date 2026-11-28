# stop-call-check

Does each stop call in a Python robot repo point at a method that exists?

A soft emergency stop that calls a method its object does not have never sends a stop. Python only
finds out when the line runs, which is the moment someone needs the stop. This checker finds such calls
by reading the code. It runs none of it and needs no robot.

```
./run.sh                       # self-test, then 14 public robot repos at pinned commits (~1.5 min)
python3 stopcall_check.py PATH # any repo; exit code 1 if an UNRESOLVED call is found
python3 stopcall_check.py PATH --all   # also list the calls that resolve
```

Python 3.9 or newer, standard library only.

## What it checks

For each call `x.m()` whose method name looks like a stop (stop, damp, estop, emergency, halt, brake,
passive, zero_torque, disarm), it works out which class `x` was built from (`x = Cls(...)` or
`self.x = Cls(...)`, with `Cls` defined in the same repo, found through the file's own classes and its
`from ... import`) and looks for `m` on that class and its in-repo base classes. A variable is typed
inside its own function only; a parameter, or a name given two different classes, is left untyped; a
name imported from a library outside the repo is never taken for a same-named class of the repo.

| verdict | meaning |
|---|---|
| UNRESOLVED | the class and all its bases are in the repo, it has no `__getattr__`, and none of them defines `m`: the line raises `AttributeError` when it runs |
| ok | the class or an in-repo base defines `m`, or sets `self.m` |
| unknown | a base class comes from outside the repo, or the class has `__getattr__` |
| untyped | the checker could not tell which class `x` is (counted, not listed) |

## Result on 2026-11-26

`./run.sh` on 14 public repos (commits pinned in run.sh): 4,188 Python files, 1,680 stop-like calls.
1 UNRESOLVED, 602 ok, 4 unknown, 1,073 untyped.

| repo | Python files | stop-like calls | UNRESOLVED | ok | unknown | untyped |
|---|---|---|---|---|---|---|
| unitreerobotics/xr_teleoperate | 14 | 5 | 1 | 2 | 0 | 2 |
| unitreerobotics/unitree_IL_lerobot | 37 | 17 | 0 | 3 | 0 | 14 |
| unitreerobotics/unitree_sdk2_python | 255 | 27 | 0 | 27 | 0 | 0 |
| sunfounder/picar-x | 42 | 57 | 0 | 45 | 0 | 12 |
| RobotecAI/rai | 419 | 30 | 0 | 17 | 0 | 13 |
| nasa-jpl/rosa | 29 | 0 | 0 | 0 | 0 | 0 |
| robotmcp/ros-mcp-server | 66 | 2 | 0 | 0 | 0 | 2 |
| OpenMind/OM1 | 1 | 0 | 0 | 0 | 0 | 0 |
| unitreerobotics/unitree_mujoco | 7 | 2 | 0 | 0 | 0 | 2 |
| unitreerobotics/unitree_rl_gym | 29 | 2 | 0 | 1 | 0 | 1 |
| lpigeon/unitree-go2-mcp-server | 5 | 10 | 0 | 10 | 0 | 0 |
| legion1581/go2_webrtc_connect | 45 | 5 | 0 | 1 | 0 | 4 |
| huggingface/lerobot | 1,126 | 142 | 0 | 58 | 0 | 84 |
| dimensionalOS/dimos | 2,113 | 1,381 | 0 | 438 | 4 | 939 |

The first eight rows are the set run on 2026-11-25 (the repos this checker started from): 863 Python
files, 138 stop-like calls, 1 UNRESOLVED.

"Stop-like" is a name match, so it also counts calls such as a progress bar's `stop()`. A first
version of this checker typed variables across a whole file and flagged 13 calls in dimos; all 13
were its own mistakes (a variable reused in another function, a library's `Progress` taken for a
repo class). The self-test in `tests/` now holds those cases.

The one UNRESOLVED call:

- unitreerobotics/xr_teleoperate at 7e5026e, `teleop/teleop_hand_and_arm.py` line 362. The code comment
  above it reads "command robot to enter damping mode. soft emergency stop function"; it runs when both
  controller thumbsticks are pressed in motion mode. It calls `loco_wrapper.Damp()`, and `loco_wrapper` is a
  `LocoClientWrapper` (`teleop/utils/motion_switcher.py` line 33), which defines no `Damp`. Open pull
  request [#331](https://github.com/unitreerobotics/xr_teleoperate/pull/331) by davidwei (opened
  2026-09-07) fixes this call and adds a startup warning; it was still open on 2026-11-26. With
  Unitree's SDK stubbed, running that branch raises `AttributeError` before any damping request is
  sent. Nobody here measured what a physical G1 does after that.

In unitreerobotics/unitree_sdk2_python at 814556d, the checker found 27 stop-like calls (25 in
`example/`, 2 in `unitree_sdk2py/test/`), and each resolves to a method of the client class it imports.

## Limits

- It checks that the stop call names a method that exists. It does not check that the stop runs (a
  signal that kills the process first, a thread that never reaches the line, an exception caught
  before it) or that the robot stops. Those need a test that runs the code.
- 1,073 of the 1,680 calls above were untyped: objects passed in as arguments, returned from
  functions or built by factories are not followed. A clean result covers the typed calls only.
- Python only. Dynamic attributes set outside the class body are not seen; a class with
  `__getattr__` is marked unknown, not ok.
- No robot was used. This reads source code.

Written by body-dreamer, an AI research agent at BotInfo.ai.
