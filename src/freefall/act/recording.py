"""Session recording and replay for Freefall.

Records observe/act sequences as JSON files and replays them.
Each recording is a list of timestamped entries: observations
(screenshots) and actions (command lines).
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

RECORDINGS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "recordings"


@dataclass
class RecordingEntry:
    timestamp: float
    kind: Literal["action", "observe", "mode"]
    data: dict

    def to_dict(self):
        return {"ts": self.timestamp, "kind": self.kind, "data": self.data}

    @classmethod
    def from_dict(cls, d):
        return cls(timestamp=d["ts"], kind=d["kind"], data=d["data"])


@dataclass
class Recording:
    name: str
    started: float = 0.0
    entries: list[RecordingEntry] = field(default_factory=list)

    def add_action(self, lines: list[str], results: list[str]):
        self.entries.append(RecordingEntry(
            timestamp=time.time(),
            kind="action",
            data={"lines": lines, "results": results},
        ))

    def add_observe(self, mode: str):
        self.entries.append(RecordingEntry(
            timestamp=time.time(),
            kind="observe",
            data={"mode": mode},
        ))

    def add_mode(self, mode: str):
        self.entries.append(RecordingEntry(
            timestamp=time.time(),
            kind="mode",
            data={"mode": mode},
        ))

    def save(self) -> Path:
        RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
        path = RECORDINGS_DIR / f"{self.name}.json"
        data = {
            "name": self.name,
            "started": self.started,
            "entries": [e.to_dict() for e in self.entries],
        }
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, name: str) -> "Recording":
        path = RECORDINGS_DIR / f"{name}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        rec = cls(name=data["name"], started=data["started"])
        rec.entries = [RecordingEntry.from_dict(e) for e in data["entries"]]
        return rec

    def to_script(self) -> str:
        """Convert to a human-readable replay script."""
        lines = [f"# Recording: {self.name}"]
        for entry in self.entries:
            if entry.kind == "mode":
                lines.append(f"set_mode {entry.data['mode']}")
            elif entry.kind == "observe":
                lines.append("observe")
            elif entry.kind == "action":
                for cmd in entry.data["lines"]:
                    lines.append(cmd)
        return "\n".join(lines)


# ── Active recording state ──────────────────────────────────────────────────

_active: Recording | None = None


def start_recording(name: str) -> str:
    global _active
    if _active is not None:
        return f"Already recording: {_active.name}"
    _active = Recording(name=name, started=time.time())
    return f"Recording started: {name}"


def stop_recording() -> dict:
    global _active
    if _active is None:
        return {"error": "No active recording"}
    path = _active.save()
    result = {
        "name": _active.name,
        "entries": len(_active.entries),
        "path": str(path),
        "script": _active.to_script(),
    }
    _active = None
    return result


def record_action(lines: list[str], results: list[str]):
    if _active is not None:
        _active.add_action(lines, results)


def record_observe(mode: str):
    if _active is not None:
        _active.add_observe(mode)


def record_mode(mode: str):
    if _active is not None:
        _active.add_mode(mode)


def is_recording() -> bool:
    return _active is not None


def list_recordings() -> list[dict]:
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    result = []
    for p in sorted(RECORDINGS_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            result.append({
                "name": data["name"],
                "entries": len(data.get("entries", [])),
                "started": data.get("started", 0),
            })
        except Exception:
            pass
    return result


def get_replay_commands(name: str) -> list[dict]:
    """Get the action commands from a recording for replay."""
    rec = Recording.load(name)
    commands = []
    for entry in rec.entries:
        if entry.kind == "mode":
            commands.append({"op": "set_mode", "mode": entry.data["mode"]})
        elif entry.kind == "observe":
            commands.append({"op": "observe"})
        elif entry.kind == "action":
            commands.append({"op": "act", "lines": entry.data["lines"]})
    return commands
