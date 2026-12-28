"""Safety tier classification for Freefall commands.

Classifies every act command into one of four tiers:
  read       — observe, decide, tree (no side effects)
  mutate     — click, type, press, scroll, move, drag (reversible UI changes)
  destructive — commands targeting dangerous shortcuts or actions
  exec       — system-level commands (win+r, launching apps)

The tier is returned with every action result so the caller
(Claude) can make informed decisions about confirmation.
"""

from typing import Literal

Tier = Literal["read", "mutate", "destructive", "exec"]

# Shortcuts that launch or affect system state
EXEC_SHORTCUTS = {
    "win+r", "win+e", "win+i", "win+x",
    "ctrl+shift+esc", "ctrl+alt+delete",
    "win+d", "win+l", "win+tab",
}

# Shortcuts that can destroy data
DESTRUCTIVE_SHORTCUTS = {
    "ctrl+w", "alt+f4",
    "ctrl+shift+delete",
    "delete", "ctrl+d",
}

# Dangerous text patterns (typed into Run dialog etc.)
EXEC_TEXT_PATTERNS = [
    "cmd", "powershell", "pwsh", "regedit", "mmc", "taskmgr",
    "shutdown", "restart", "logoff",
]


def classify_command(cmd: str) -> Tier:
    """Classify a single freefall_act command line into a safety tier."""
    parts = cmd.strip().lower().split()
    if not parts:
        return "read"

    verb = parts[0]

    if verb in ("move",):
        return "mutate"

    if verb == "click":
        return "mutate"

    if verb == "drag":
        return "mutate"

    if verb == "scroll":
        return "mutate"

    if verb == "type":
        text = cmd.strip()
        # Check if typing something that could be a command
        if len(parts) > 1:
            typed = " ".join(parts[1:]).strip('"').strip("'").lower()
            for pat in EXEC_TEXT_PATTERNS:
                if typed.startswith(pat):
                    return "exec"
        return "mutate"

    if verb == "press":
        if len(parts) > 1:
            key = "+".join(parts[1:]).lower()
            # Normalize: "press alt + f4" → "alt+f4"
            key = key.replace(" ", "").replace("++", "+")
            if key in EXEC_SHORTCUTS:
                return "exec"
            if key in DESTRUCTIVE_SHORTCUTS:
                return "destructive"
        return "mutate"

    return "read"


def classify_batch(lines: list[str]) -> dict:
    """Classify a batch of commands and return the highest tier + per-command tiers."""
    tiers = [classify_command(line) for line in lines]
    tier_order = {"read": 0, "mutate": 1, "destructive": 2, "exec": 3}
    max_tier = max(tiers, key=lambda t: tier_order.get(t, 0)) if tiers else "read"
    return {
        "batch_tier": max_tier,
        "commands": [{"line": line, "tier": tier} for line, tier in zip(lines, tiers)],
    }


def tier_description(tier: Tier) -> str:
    """Human-readable description of what a tier means."""
    return {
        "read": "Read-only observation, no side effects",
        "mutate": "UI interaction that changes visible state (reversible)",
        "destructive": "May close windows or delete data",
        "exec": "Launches programs or affects system state",
    }.get(tier, "Unknown tier")
