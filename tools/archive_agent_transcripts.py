#!/usr/bin/env python3
"""Archive VibeGame sub-agent conversation records older than N days.

Scope = the current project's agent transcripts only:

  * Claude Code : ~/.claude/projects/<project-slug>/<session>.jsonl
                  ~/.claude/projects/<project-slug>/<session>/subagents/*.jsonl
                  ~/.claude/projects/<project-slug>/<session>/session-memory/*.md
  * Codex       : ~/.codex/sessions/**/rollout-*.jsonl  (cwd == project root)

Selection is per file: a record is archived when its mtime is older than the
cutoff.  Nothing is deleted - records are *moved* into an archive tree and a
manifest records the mapping so any file can be restored.

Sessions that still belong to a live teammate keep a symlink at the original
path, so `claude --resume <id>`, `vibegame lead log` and the dashboard keep
working after the archive run.

Usage:
    python3 tools/archive_agent_transcripts.py --days 3 --dry-run
    python3 tools/archive_agent_transcripts.py --days 3
    python3 tools/archive_agent_transcripts.py --restore .vibegame/logs/archive/agent-transcripts/2026-12/manifest.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"
CODEX_SESSIONS = Path.home() / ".codex" / "sessions"
TEAM_STATE = REPO_ROOT / ".vibegame" / "team" / "state.json"
DASHBOARD_DB = REPO_ROOT / ".vibegame" / "dashboard" / "dashboard.db"
ARCHIVE_BASE = REPO_ROOT / ".vibegame" / "logs" / "archive" / "agent-transcripts"

# Records that are not conversation transcripts.
CLAUDE_SKIP_DIRS = {"memory"}


def project_slug() -> str:
    """Claude Code's slug for the project root (path with / replaced by -).

    Claude Code keeps the leading separator, e.g. /home/shoko/code/game
    becomes -home-shoko-code-game.
    """
    return str(REPO_ROOT).replace("/", "-")


def claude_root() -> Path:
    return CLAUDE_PROJECTS / project_slug()


def local_ts(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def live_session_ids() -> set[str]:
    """Session ids of teammates that are still registered in the team state."""
    ids: set[str] = set()
    if not TEAM_STATE.exists():
        return ids
    try:
        data = json.loads(TEAM_STATE.read_text())
    except Exception:
        return ids
    for agent in (data.get("agents") or {}).values():
        sid = agent.get("session_id")
        if sid:
            ids.add(sid)
    return ids


def codex_cwd(path: Path) -> str | None:
    """Read the working directory from a Codex rollout's session_meta line."""
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            first = handle.readline()
    except OSError:
        return None
    if not first.strip():
        return None
    try:
        entry = json.loads(first)
    except json.JSONDecodeError:
        return None
    payload = entry.get("payload") if isinstance(entry.get("payload"), dict) else {}
    cwd = payload.get("cwd") or entry.get("cwd")
    return cwd


def codex_session_id(path: Path) -> str:
    """Pull the uuid session id out of a rollout-<timestamp>-<session-id>.jsonl name."""
    match = re.search(
        r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", path.stem
    )
    return match.group(1) if match else path.stem


def open_files() -> set[str]:
    """Paths a running process currently holds open (transcripts being written)."""
    held: set[str] = set()
    proc = Path("/proc")
    if not proc.is_dir():
        return held
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        fd_dir = entry / "fd"
        try:
            fds = list(fd_dir.iterdir())
        except (OSError, PermissionError):
            continue
        for fd in fds:
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            if target.startswith("/") and not target.startswith("/proc/"):
                held.add(target)
    return held


def collect_candidates() -> list[dict]:
    """Every conversation record that belongs to this project."""
    records: list[dict] = []
    root = claude_root()
    if root.is_dir():
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if rel.parts and rel.parts[0] in CLAUDE_SKIP_DIRS:
                continue
            is_transcript = path.suffix == ".jsonl"
            is_session_memory = "session-memory" in rel.parts and path.suffix == ".md"
            if not (is_transcript or is_session_memory):
                continue
            # <session>.jsonl -> session id is the file stem;
            # <session>/subagents/... -> session id is the first path part.
            session_id = Path(rel.parts[0]).stem if rel.parts[0].endswith(".jsonl") else rel.parts[0]
            records.append(
                {
                    "source": "claude",
                    "path": path,
                    "session_id": session_id,
                }
            )

    if CODEX_SESSIONS.is_dir():
        for path in sorted(CODEX_SESSIONS.rglob("rollout-*.jsonl")):
            cwd = codex_cwd(path)
            if not cwd:
                continue
            if os.path.realpath(cwd) != os.path.realpath(str(REPO_ROOT)):
                continue
            records.append(
                {
                    "source": "codex",
                    "path": path,
                    "session_id": codex_session_id(path),
                }
            )
    return records


def archive_dest(record: dict, bucket: Path) -> Path:
    """Mirror the source absolute path under the archive bucket.

    Mirroring keeps `.codex/sessions/` inside the archived path, which the
    dashboard uses to tell a Codex rollout from a Claude transcript.
    """
    return bucket / str(record["path"]).lstrip("/")


def plan(records: list[dict], cutoff: float, bucket: Path) -> list[dict]:
    held = open_files()
    picks = []
    for record in records:
        stat = record["path"].stat()
        if stat.st_mtime >= cutoff:
            continue
        if str(record["path"]) in held:
            # A live process is writing this transcript right now - never move it.
            continue
        picks.append(
            {
                "source": record["source"],
                "session_id": record["session_id"],
                "original": str(record["path"]),
                "archived": str(archive_dest(record, bucket)),
                "size": stat.st_size,
                "mtime": local_ts(stat.st_mtime),
                "mtime_epoch": stat.st_mtime,
            }
        )
    picks.sort(key=lambda item: (item["session_id"], item["original"]))
    return picks


def human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f}{unit}"
        value /= 1024
    return f"{value:.1f}GB"


def write_manifest(bucket: Path, picks: list[dict]) -> Path:
    manifest = bucket / "manifest.jsonl"
    with manifest.open("w", encoding="utf-8") as handle:
        for item in picks:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    return manifest


def write_readme(bucket: Path, days: int, cutoff: float, picks: list[dict], total: int) -> None:
    sessions = sorted({item["session_id"] for item in picks if item["session_id"]})
    lines = [
        "# Agent transcript archive",
        "",
        f"- Archived on : {local_ts(time.time())}",
        f"- Rule        : record mtime older than {days} day(s) (cutoff {local_ts(cutoff)})",
        f"- Records     : {len(picks)} files / {human(total)}",
        f"- Sessions    : {len(sessions)}",
        "",
        "## Layout",
        "",
        "- `claude/<project-slug>/<session>.jsonl` - Claude Code main transcript",
        "- `claude/<project-slug>/<session>/subagents/*.jsonl` - Claude Code sub-agent transcripts",
        "- `claude/<project-slug>/<session>/session-memory/*.md` - session summaries",
        "- `codex/<YYYY>/<MM>/<DD>/rollout-*.jsonl` - Codex rollouts for this project",
        "- `manifest.jsonl` - one row per archived file (original path, archived path, size, mtime)",
        "",
        "## Restore",
        "",
        "Move a record back to its original path (see `manifest.jsonl`):",
        "",
        "```bash",
        "python3 tools/archive_agent_transcripts.py --restore <archive-dir>/manifest.jsonl",
        "```",
        "",
        "Symlinked originals (live teammate sessions) are restored by removing the symlink first;",
        "the script does that for you.",
        "",
        "## Sessions in this batch",
        "",
    ]
    lines += [f"- `{session}`" for session in sessions]
    (bucket / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def repoint_dangling_sessions(picks: list[dict]) -> int:
    """Sessions whose main transcript was already gone keep their archived summary.

    Their dashboard row pointed at a path that no longer exists long before the
    archive; the archived session summary is the closest surviving record.
    """
    if not DASHBOARD_DB.exists():
        return 0
    summaries: dict[str, str] = {}
    for item in picks:
        if item["source"] != "claude":
            continue
        archived = Path(item["archived"])
        if archived.name != "summary.md":
            continue
        session_id = archived.parent.parent.name
        if session_id:
            summaries[session_id] = str(archived)
    if not summaries:
        return 0
    conn = sqlite3.connect(DASHBOARD_DB, timeout=15)
    updated = 0
    try:
        conn.execute("PRAGMA busy_timeout = 15000")
        for session_id, summary in summaries.items():
            original = claude_root() / f"{session_id}.jsonl"
            if original.exists():
                # The main transcript is still live - nothing to repoint.
                continue
            cur = conn.execute(
                "UPDATE sessions SET transcript_path = ? WHERE transcript_path = ?",
                (summary, str(original)),
            )
            updated += cur.rowcount or 0
        conn.commit()
    finally:
        conn.close()
    return updated


def update_dashboard_db(picks: list[dict]) -> int:
    """Point the dashboard at the archived transcripts so history stays readable."""
    if not DASHBOARD_DB.exists():
        return 0
    mapping: dict[str, str] = {}
    for item in picks:
        mapping[item["original"]] = item["archived"]
    updated = 0
    conn = sqlite3.connect(DASHBOARD_DB, timeout=15)
    try:
        conn.execute("PRAGMA busy_timeout = 15000")
        for original, archived in mapping.items():
            cur = conn.execute(
                "UPDATE sessions SET transcript_path = ? WHERE transcript_path = ?",
                (archived, original),
            )
            updated += cur.rowcount or 0
        conn.commit()
    finally:
        conn.close()
    return updated


def do_archive(
    picks: list[dict],
    bucket: Path,
    live: set[str],
    dry_run: bool,
    days: float,
    cutoff: float,
) -> dict:
    stats = {"moved": 0, "symlinked": 0, "bytes": 0, "skipped": 0}
    for item in picks:
        src = Path(item["original"])
        dest = Path(item["archived"])
        if not src.exists():
            stats["skipped"] += 1
            continue
        if dry_run:
            stats["moved"] += 1
            stats["bytes"] += item["size"]
            if item["session_id"] in live:
                stats["symlinked"] += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        stats["moved"] += 1
        stats["bytes"] += item["size"]
        if item["session_id"] in live:
            # Keep the original path resolvable: the live CLI appends through it
            # and `claude --resume <id>` still finds the transcript.
            os.symlink(str(dest), str(src))
            stats["symlinked"] += 1
    if not dry_run:
        write_manifest(bucket, picks)
        write_readme(bucket, days, cutoff, picks, stats["bytes"])
        stats["db_rows"] = update_dashboard_db(picks)
        stats["db_rows"] += repoint_dangling_sessions(picks)
    return stats


def restore_dashboard_db(picks: list[dict]) -> int:
    """Point the dashboard back at the original transcript paths."""
    if not DASHBOARD_DB.exists():
        return 0
    conn = sqlite3.connect(DASHBOARD_DB, timeout=15)
    updated = 0
    try:
        conn.execute("PRAGMA busy_timeout = 15000")
        for item in picks:
            cur = conn.execute(
                "UPDATE sessions SET transcript_path = ? WHERE transcript_path = ?",
                (item["original"], item["archived"]),
            )
            updated += cur.rowcount or 0
        conn.commit()
    finally:
        conn.close()
    return updated


def do_restore(manifest: Path) -> int:
    restored = 0
    with manifest.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            archived = Path(item["archived"])
            original = Path(item["original"])
            if not archived.exists():
                continue
            original.parent.mkdir(parents=True, exist_ok=True)
            if original.is_symlink():
                original.unlink()
            shutil.move(str(archived), str(original))
            restored += 1
    picks = []
    with manifest.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                picks.append(json.loads(line))
    print(f"Restored {restored} record(s) from {manifest}")
    print(f"Dashboard rows repointed: {restore_dashboard_db(picks)}")
    return restored


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=float, default=3.0, help="Age threshold in days (default: 3).")
    parser.add_argument("--dry-run", action="store_true", help="List what would be archived, move nothing.")
    parser.add_argument("--restore", type=Path, help="Restore records listed in a manifest.jsonl.")
    args = parser.parse_args()

    if args.restore:
        return 0 if do_restore(args.restore) >= 0 else 1

    cutoff = time.time() - args.days * 86400
    bucket = ARCHIVE_BASE / datetime.now().strftime("%Y-%m")
    live = live_session_ids()
    records = collect_candidates()
    picks = plan(records, cutoff, bucket)

    total = sum(item["size"] for item in picks)
    print(f"Archive bucket : {bucket}")
    print(f"Cutoff         : {local_ts(cutoff)}  ({args.days} day(s) ago)")
    print(f"Candidates     : {len(records)} record(s) of this project")
    print(f"To archive      : {len(picks)} record(s) / {human(total)}")

    by_session: dict[str, list[dict]] = {}
    for item in picks:
        by_session.setdefault(item["session_id"], []).append(item)
    for session in sorted(by_session):
        group = by_session[session]
        mark = " [live -> symlink kept]" if session in live else ""
        print(
            f"  - {session or '<no session>'}  {len(group):3d} file(s)  "
            f"{human(sum(i['size'] for i in group)):>10s}  "
            f"last={max(i['mtime'] for i in group)}{mark}"
        )

    stats = do_archive(picks, bucket, live, args.dry_run, args.days, cutoff)
    if args.dry_run:
        print(f"\n[dry-run] would move {stats['moved']} record(s) / {human(stats['bytes'])}, "
              f"keep {stats['symlinked']} symlink(s).")
        return 0

    print(
        f"\nMoved {stats['moved']} record(s) / {human(stats['bytes'])} -> {bucket}\n"
        f"Symlinks kept  : {stats['symlinked']} (live teammate sessions)\n"
        f"Dashboard rows : {stats.get('db_rows', 0)} transcript_path updated\n"
        f"Manifest       : {bucket / 'manifest.jsonl'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
