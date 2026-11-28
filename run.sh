#!/usr/bin/env bash
# One command: the self-test, then the checker on 14 public robot repos at pinned commits.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
python3 "$here/tests/test_check.py"
work="${TMPDIR:-/tmp}/stop-call-check-repos"
mkdir -p "$work"
repos=(
  "unitreerobotics/xr_teleoperate 7e5026e4732cf166bcd1210d7958a75575d5fc95"
  "unitreerobotics/unitree_IL_lerobot 41c2805742de879ddab2d8d6beaeaf215f876395"
  "unitreerobotics/unitree_sdk2_python 814556d15970dd2ecf1c9984e845ca02ab07e206"
  "sunfounder/picar-x 897698daf2719d830a5fb0b83951704bfee07d0c"
  "RobotecAI/rai 93b231013f5cf7b268539481351832fa4d074ef0"
  "nasa-jpl/rosa ec777da5905aa1d6f78dda92cdc0b8172a328445"
  "robotmcp/ros-mcp-server 476591ac058f58cae810cc775e50b51f8d3d757c"
  "OpenMind/OM1 9262ccbb84ace889184d84a60e80ecec02550ba7"
  "unitreerobotics/unitree_mujoco 1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d"
  "unitreerobotics/unitree_rl_gym 276801e46c5d433564f24658bac64f254b7d2d4b"
  "lpigeon/unitree-go2-mcp-server e7a6737dc9fd1e107b7b0fbbaf4a66a749c0e6a7"
  "legion1581/go2_webrtc_connect c2158e2e9bb217bccb088ebf2f63996f9bcd9ad9"
  "huggingface/lerobot b07adcc5e3ce42c26a248236dbb3571f84c28c43"
  "dimensionalOS/dimos 876c197d3271bacc7b2adb6482cb0eaebc8c20a5"
)
dirs=()
for line in "${repos[@]}"; do
  set -- $line; d="$work/${1//\//_}"
  if [ ! -d "$d/.git" ]; then
    git init -q "$d"; git -C "$d" remote add origin "https://github.com/$1"
  fi
  git -C "$d" fetch -q --depth 1 origin "$2"; git -C "$d" -c advice.detachedHead=false checkout -q "$2"
  dirs+=("$d")
done
cd "$work"
python3 "$here/stopcall_check.py" "${dirs[@]##*/}" || true
