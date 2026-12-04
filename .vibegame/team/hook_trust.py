#!/usr/bin/env python3
"""Keep Codex hook trust hashes in sync with `~/.codex/hooks.json`.

Codex runs a user-level hook only when the persisted `trusted_hash` in
`~/.codex/config.toml` matches the hash of the hook declaration. Editing
`hooks.json` therefore invalidates trust: the hook silently stops running
until a human re-approves it in the startup review screen.

That matters for the quota guard. A stale trust hash does not fail loudly, it
just stops the guard, and the team keeps spending tokens until the window
closes.

This tool reproduces Codex's declaration hash so trust can be refreshed from
the command line:

    python3 .vibegame/team/hook_trust.py --check    # report drift
    python3 .vibegame/team/hook_trust.py --apply    # write the hashes
    python3 .vibegame/team/hook_trust.py --verify   # compare against Codex

The hash mirrors `codex-rs/hooks/src/engine/discovery.rs::hook_hash`:
the normalized hook identity is serialized to TOML, converted to JSON with
object keys sorted, and hashed with SHA-256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

HOOKS_PATH = Path.home() / ".codex" / "hooks.json"
CONFIG_PATH = Path.home() / ".codex" / "config.toml"

# Codex normalizes a missing timeout to ten minutes and clamps it to >= 1s.
DEFAULT_TIMEOUT_SEC = 600
# Codex drops an explicit additionalContextLimit equal to its own default.
DEFAULT_ADDITIONAL_CONTEXT_LIMIT = 2500

# `hook_event_key_label` in codex-rs/hooks/src/lib.rs.
EVENT_LABELS = {
    "PreModelRequest": "pre_model_request",
    "PostModelRequest": "post_model_request",
    "PreToolUse": "pre_tool_use",
    "PermissionRequest": "permission_request",
    "PostToolUse": "post_tool_use",
    "PreCompact": "pre_compact",
    "PostCompact": "post_compact",
    "SessionStart": "session_start",
    "SessionEnd": "session_end",
    "UserPromptSubmit": "user_prompt_submit",
    "SubagentStart": "subagent_start",
    "SubagentStop": "subagent_stop",
    "Stop": "stop",
    "Interrupt": "interrupt",
}

STATE_HEADER = re.compile(r'^\[hooks\.state\."(?P<key>.*)"\]\s*$')
TRUST_LINE = re.compile(r'^trusted_hash\s*=\s*"(?P<hash>[^"]*)"\s*$')


class TrustError(RuntimeError):
    """Raised when the local state cannot be read or written safely."""


def normalize_handler(handler: dict) -> dict:
    """Mirror Codex's `NormalizedHandler.config` for a command hook."""
    if handler.get("type") != "command":
        raise TrustError(f"unsupported hook handler type: {handler.get('type')!r}")

    normalized: dict = {
        "type": "command",
        "command": handler["command"],
        # `commandWindows` is always None after Codex normalizes a JSON hook.
        "timeout": max(int(handler.get("timeout", DEFAULT_TIMEOUT_SEC)), 1),
        "async": bool(handler.get("async", False)),
    }
    status_message = handler.get("statusMessage")
    if status_message is not None:
        normalized["statusMessage"] = status_message
    limit = handler.get("additionalContextLimit")
    if limit is not None and int(limit) != DEFAULT_ADDITIONAL_CONTEXT_LIMIT:
        normalized["additionalContextLimit"] = int(limit)
    return normalized


def declaration_hash(event_label: str, group: dict, handler: dict) -> str:
    """Hash one hook declaration the way Codex does."""
    identity: dict = {
        "event_name": event_label,
        "hooks": [normalize_handler(handler)],
    }
    matcher = group.get("matcher")
    if matcher is not None:
        identity["matcher"] = matcher

    blob = json.dumps(
        identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()


def collect_hooks(hooks_path: Path = HOOKS_PATH) -> dict[str, str]:
    """Map every hook's state key to its current declaration hash."""
    try:
        data = json.loads(hooks_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TrustError(f"hooks file not found: {hooks_path}") from exc
    except json.JSONDecodeError as exc:
        raise TrustError(f"hooks file is not valid JSON: {exc}") from exc

    events = data.get("hooks") or {}
    resolved: dict[str, str] = {}
    for event, groups in events.items():
        label = EVENT_LABELS.get(event)
        if label is None:
            raise TrustError(f"unknown hook event in {hooks_path}: {event!r}")
        for group_index, group in enumerate(groups):
            for handler_index, handler in enumerate(group.get("hooks") or []):
                key = f"{hooks_path}:{label}:{group_index}:{handler_index}"
                resolved[key] = declaration_hash(label, group, handler)
    return resolved


def read_trust(config_path: Path = CONFIG_PATH) -> dict[str, str]:
    """Map every persisted hook state key to its trusted hash."""
    try:
        text = config_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise TrustError(f"config file not found: {config_path}") from exc

    trust: dict[str, str] = {}
    current_key: str | None = None
    for line in text.splitlines():
        header = STATE_HEADER.match(line)
        if header:
            current_key = header.group("key")
            continue
        if line.lstrip().startswith("["):
            current_key = None
            continue
        if current_key is None:
            continue
        match = TRUST_LINE.match(line)
        if match:
            trust[current_key] = match.group("hash")
    return trust


def apply_trust(wanted: dict[str, str], config_path: Path = CONFIG_PATH) -> list[str]:
    """Write the declaration hashes into the config, returning the keys touched."""
    try:
        text = config_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise TrustError(f"config file not found: {config_path}") from exc

    lines = text.splitlines()
    out: list[str] = []
    touched: list[str] = []
    seen: set[str] = set()
    index = 0
    while index < len(lines):
        line = lines[index]
        header = STATE_HEADER.match(line)
        if not header:
            out.append(line)
            index += 1
            continue

        key = header.group("key")
        seen.add(key)
        out.append(line)
        index += 1
        block: list[str] = []
        while index < len(lines) and not lines[index].lstrip().startswith("["):
            block.append(lines[index])
            index += 1

        target = wanted.get(key)
        if target is None:
            out.extend(block)
            continue

        replaced = False
        for block_line in block:
            match = TRUST_LINE.match(block_line)
            if match:
                if match.group("hash") != target:
                    out.append(f'trusted_hash = "{target}"')
                    touched.append(key)
                else:
                    out.append(block_line)
                replaced = True
            else:
                out.append(block_line)
        if not replaced:
            out.append(f'trusted_hash = "{target}"')
            touched.append(key)

    missing = [key for key in wanted if key not in seen]
    for key in missing:
        if out and out[-1].strip():
            out.append("")
        out.append(f'[hooks.state."{key}"]')
        out.append(f'trusted_hash = "{wanted[key]}"')
        touched.append(key)

    if touched:
        config_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return touched


def codex_hashes(cwds: list[str], timeout: float = 45.0) -> dict[str, str]:
    """Ask Codex itself for the hash of every hook it loads.

    The app server speaks JSON-RPC over stdio and answers asynchronously, so
    the process is driven by a reader thread rather than by a blocking call.
    """
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "clientInfo": {"name": "hook-trust", "title": None, "version": "0.1.0"}
        },
    }
    listing = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "hooks/list",
        "params": {"cwds": cwds},
    }

    found: dict[str, str] = {}
    proc = subprocess.Popen(
        ["codex", "app-server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )

    def read() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") != 2:
                continue
            for entry in (message.get("result") or {}).get("data") or []:
                for hook in entry.get("hooks") or []:
                    key = hook.get("key")
                    digest = hook.get("currentHash")
                    if key and digest:
                        found[key] = digest
            return

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(request) + "\n")
        proc.stdin.write(json.dumps(listing) + "\n")
        proc.stdin.flush()
        reader.join(timeout)
    finally:
        proc.kill()
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Codex hook trust hashes")
    parser.add_argument("--check", action="store_true", help="report drift only")
    parser.add_argument("--apply", action="store_true", help="write the hashes")
    parser.add_argument("--verify", action="store_true", help="compare against Codex")
    parser.add_argument(
        "--hooks", default=str(HOOKS_PATH), help="path to the Codex hooks file"
    )
    parser.add_argument(
        "--config", default=str(CONFIG_PATH), help="path to the Codex config file"
    )
    parser.add_argument(
        "--cwd", default=str(Path.cwd()), help="working directory to inspect"
    )
    args = parser.parse_args()

    hooks_path = Path(args.hooks)
    config_path = Path(args.config)
    wanted = collect_hooks(hooks_path)
    trusted = read_trust(config_path)

    drift = {
        key: digest
        for key, digest in wanted.items()
        if trusted.get(key) != digest
    }

    if args.verify:
        observed = codex_hashes([args.cwd])
        mismatched = {
            key: (wanted.get(key), digest)
            for key, digest in observed.items()
            if wanted.get(key) != digest
        }
        for key, digest in sorted(observed.items()):
            state = "ok" if wanted.get(key) == digest else "MISMATCH"
            print(f"{state:9} {key}\n          codex={digest}\n          local={wanted.get(key)}")
        if mismatched:
            print(f"\n{len(mismatched)} hook(s) disagree with Codex", file=sys.stderr)
            return 1
        print("\nall hooks agree with Codex")
        return 0

    if args.apply:
        touched = apply_trust(wanted, config_path)
        for key in touched:
            print(f"trusted {key}")
        if not touched:
            print("trust state already up to date")
        return 0

    for key, digest in sorted(wanted.items()):
        state = "trusted" if trusted.get(key) == digest else "DRIFT"
        print(f"{state:8} {key}\n         want={digest}\n         have={trusted.get(key, '-')}")
    if drift:
        print(f"\n{len(drift)} hook(s) need re-trust; run with --apply")
        return 1
    print("\nall hooks trusted")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except TrustError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
