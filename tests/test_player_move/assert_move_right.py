#!/usr/bin/env python3
"""Assert holding move_right increases the hero's world x.

Usage: assert_move_right.py <before.json> <after.json>
"""
import json
import sys


def load(path):
    with open(path) as fh:
        return json.load(fh)


def hero(snap):
    for node in snap.get("nodes", {}).values():
        if node.get("name") == "Hero":
            return node
    return None


def main():
    if len(sys.argv) < 3:
        print("FAIL assert_move_right: need <before.json> <after.json>")
        return 1
    before = hero(load(sys.argv[1]))
    after = hero(load(sys.argv[2]))
    if before is None or after is None:
        print("FAIL assert_move_right: Hero node missing from snapshot")
        return 1

    x0 = before["transform"]["x"]
    x1 = after["transform"]["x"]
    runtime = after.get("runtime") or {}
    state = runtime.get("state")
    facing = runtime.get("facing")
    vx = after.get("physics", {}).get("vx")

    errors = []
    if x1 <= x0 + 20:
        errors.append(f"hero x did not increase: {x0:.2f} -> {x1:.2f}")
    if state != "run":
        errors.append(f"expected runtime.state 'run' while moving, got {state!r}")
    if facing != 1:
        errors.append(f"expected runtime.facing 1 while holding move_right, got {facing!r}")
    if not (vx or 0) > 0:
        errors.append(f"expected positive physics.vx while holding move_right, got {vx!r}")

    if errors:
        print("FAIL assert_move_right:")
        for err in errors:
            print("  -", err)
        return 1

    print(f"PASS assert_move_right: x {x0:.2f} -> {x1:.2f} (+{x1 - x0:.2f}) state={state} facing={facing} vx={vx}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
