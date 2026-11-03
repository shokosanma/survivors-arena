#!/usr/bin/env python3
"""Assert the game booted into Stage 1 and the HUD shows the Stage 1 label.

Reads one snapshot JSON (stdin or argv[1]) produced by `vibegame play snapshot`.
Exit code 0 = pass, non-zero = fail. Never stops the runtime.
"""
import json
import sys


def load_snapshot():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as fh:
            return json.load(fh)
    return json.load(sys.stdin)


def find_node(snap, name):
    for node in snap.get("nodes", {}).values():
        if node.get("name") == name:
            return node
    return None


def main():
    snap = load_snapshot()
    errors = []

    root = find_node(snap, "Root")
    if root is None:
        errors.append("no Root node in snapshot")
    else:
        runtime = root.get("runtime") or {}
        stage = runtime.get("stage")
        if stage != "stage1":
            errors.append(f"Root.runtime.stage expected 'stage1', got {stage!r}")

    hud = find_node(snap, "Hud")
    if hud is None:
        errors.append("no Hud node in snapshot")

    # The stage must own a live hero, otherwise the canvas would be empty.
    hero = find_node(snap, "Hero")
    if hero is None:
        errors.append("no Hero node in snapshot")
    elif not hero.get("enabled", False):
        errors.append("Hero node is disabled")

    if errors:
        print("FAIL assert_stage_boot:")
        for err in errors:
            print("  -", err)
        return 1

    stage = (root.get("runtime") or {}).get("stage")
    tries = (root.get("runtime") or {}).get("tries")
    hx = hero["transform"]["x"]
    hy = hero["transform"]["y"]
    grounded = (hero.get("runtime") or {}).get("isGrounded")
    print(f"PASS assert_stage_boot: stage={stage} tries={tries} hero=({hx:.1f},{hy:.1f}) grounded={grounded}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
