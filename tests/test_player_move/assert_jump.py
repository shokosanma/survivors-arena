#!/usr/bin/env python3
"""Assert jump lifts the hero (y decreases) and the hero lands again.

Usage: assert_jump.py <prejump.json> <midjump.json> <landed.json>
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
    if len(sys.argv) < 4:
        print("FAIL assert_jump: need <prejump.json> <midjump.json> <landed.json>")
        return 1
    pre = hero(load(sys.argv[1]))
    mid = hero(load(sys.argv[2]))
    land = hero(load(sys.argv[3]))
    if pre is None or mid is None or land is None:
        print("FAIL assert_jump: Hero node missing from snapshot")
        return 1

    y0 = pre["transform"]["y"]
    y1 = mid["transform"]["y"]
    y2 = land["transform"]["y"]
    vy1 = mid.get("physics", {}).get("vy")
    mid_runtime = mid.get("runtime") or {}
    land_runtime = land.get("runtime") or {}

    errors = []
    if not y1 < y0 - 20:
        errors.append(f"hero y did not decrease on jump: {y0:.2f} -> {y1:.2f}")
    if not (vy1 or 0) < 0:
        errors.append(f"expected negative physics.vy during jump, got {vy1!r}")
    if mid_runtime.get("state") != "jump":
        errors.append(f"expected runtime.state 'jump' mid-air, got {mid_runtime.get('state')!r}")
    if mid_runtime.get("isGrounded") is not False:
        errors.append(f"expected runtime.isGrounded false mid-air, got {mid_runtime.get('isGrounded')!r}")
    if land_runtime.get("isGrounded") is not True:
        errors.append(f"expected hero grounded after landing, got {land_runtime.get('isGrounded')!r}")
    if abs(y2 - y0) > 2:
        errors.append(f"hero did not land back at spawn height: {y0:.2f} -> {y2:.2f}")

    if errors:
        print("FAIL assert_jump:")
        for err in errors:
            print("  -", err)
        return 1

    print(
        f"PASS assert_jump: y {y0:.2f} -> {y1:.2f} (airborne, vy={vy1}) -> {y2:.2f} "
        f"(grounded={land_runtime.get('isGrounded')}, state={land_runtime.get('state')})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
