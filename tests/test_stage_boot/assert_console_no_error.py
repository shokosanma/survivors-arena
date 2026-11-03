#!/usr/bin/env python3
"""Assert the runtime console captured no error-level entries.

Usage: assert_console_no_error.py [console.json]
Reads the `vibegame play console` payload from a file or stdin.
"""
import json
import sys


def load():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as fh:
            return json.load(fh)
    return json.load(sys.stdin)


def main():
    data = load()
    entries = data.get("entries", []) if isinstance(data, dict) else data
    errors = [e for e in entries if str(e.get("level", "")).lower() == "error"]
    warnings = [e for e in entries if str(e.get("level", "")).lower() == "warning"]
    if errors:
        print("FAIL assert_console_no_error:")
        for err in errors:
            print(f"  - [{err.get('source')}] {(err.get('message') or '')[:300]}")
        return 1
    print(f"PASS assert_console_no_error: entries={len(entries)} errors=0 warnings={len(warnings)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
