# freefall-mcp

A fork of [Freefall](https://github.com/walidboulanouar/freefall) (v0.3.1, MIT) that turns it into a direct MCP tool for Claude Code. No app consent, no external API key, no dry-run simulation -- Claude is the brain, Freefall is the hands.

## What this fork adds

### Core changes (make it work as a direct MCP tool)

| Change | Why |
|---|---|
| All modes enabled without app consent | Removes the desktop-app consent gate so MCP sessions can operate immediately |
| Live input injection by default | Upstream always uses `DryRunBackend` (simulates everything); this fork uses `WindowsBackend` with real `SendInput` |
| Auto-approve safety gate for local sessions | Removes per-command safety prompts that block MCP flow |
| Window auto-activation before input | `_ensure_foreground()` activates the target window so keystrokes reach it |
| `freefall_decide` returns screenshots to Claude | Returns `ImageContent` instead of calling an external vision API |

### New capability: Semantic element targeting (UIA)

Find and click UI elements by name/role instead of pixel coordinates, using Windows UI Automation via pure ctypes COM (no extra packages needed).

**New tools:**
- `freefall_tree` -- read the accessibility tree of the foreground window
- `freefall_find_element` -- find elements by role and/or name (case-insensitive substring)
- `freefall_click_element` -- click an element by its ref ID (coordinates computed automatically)

```
# Find it by name
freefall_find_element(role="button", name="Settings")
# -> [{"ref": 29, "role": "button", "name": "Settings", "center": {"x": 1250, "y": 186}, ...}]

# Click it
freefall_click_element(ref=29)
```

**Coverage varies by app:**
- Native Windows apps (Notepad, Explorer, Settings): rich tree with buttons, menus, tabs, text fields
- Chrome/Electron: window frame only (address bar, tabs, min/max/close). Web page content is NOT in UIA

### New capability: Session recording and replay

Record action sequences as JSON macros for later replay.

**New tools:**
- `freefall_record_start` / `freefall_record_stop` -- record observe/act/set_mode calls
- `freefall_recordings` -- list saved recordings
- `freefall_replay` -- replay a recording by name

Recordings are saved to `recordings/` as JSON files.

### New capability: Safety tier classification

Every `freefall_act` call automatically classifies commands and tags dangerous ones.

| Tier | Meaning | Examples |
|---|---|---|
| `read` | No side effects | `move` |
| `mutate` | Reversible UI changes | `click`, `type`, `scroll` |
| `destructive` | May close windows or delete data | `alt+f4`, `delete`, `ctrl+w` |
| `exec` | Launches programs or affects system | `win+r`, `ctrl+shift+esc` |

**New tool:** `freefall_classify` -- preview tiers before executing.

## Setup

### Prerequisites

1. Install [Freefall v0.3.1](https://github.com/walidboulanouar/freefall/releases) (provides the bundled Python and base packages)
2. Clone this repo

### Configure Claude Code

Add to your MCP config (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "freefall": {
      "command": "C:\\Program Files\\Freefall\\brain\\python\\python.exe",
      "args": ["-B", "<path-to-this-repo>/mcp_launcher.py"]
    }
  }
}
```

The launcher script automatically inserts this fork's `src/` into `sys.path` so it shadows the installed Freefall package.

### Verify

After restarting Claude Code, the following tools should be available:

**Original (9):** `freefall_observe`, `freefall_act`, `freefall_decide`, `freefall_set_mode`, `freefall_run_task`, `freefall_stop`, `freefall_tasks`, `freefall_task_status`, `freefall_point`

**New (8):** `freefall_tree`, `freefall_find_element`, `freefall_click_element`, `freefall_classify`, `freefall_record_start`, `freefall_record_stop`, `freefall_recordings`, `freefall_replay`

## Usage

```
# Set drive mode (once per session)
freefall_set_mode("drive")

# Pixel workflow -- works everywhere
freefall_observe()                          # screenshot
freefall_act(["click 640 400"])             # click by coordinates

# Semantic workflow -- for native Windows apps
freefall_find_element(role="button")        # find elements
freefall_click_element(ref=N)               # click by ref
```

### Command grammar for `freefall_act`

Coordinates are JPEG pixels (1280x720), mapped to screen coordinates automatically.

```
click X Y              left-click
click X Y right        right-click
click X Y double       double-click
type "text"            type into focused window
press KEY              key/combo: Return, ctrl+c, alt+F4, win+r, etc.
scroll X Y DX DY       scroll (DY negative = scroll down)
drag X1 Y1 X2 Y2      drag between coordinates
move X Y               move cursor without clicking
```

## Modified files

| File | What changed |
|---|---|
| `server/session.py` | All modes, consent, confirmations, untasked for local MCP |
| `server/dispatch.py` | Live backend + auto-approve for local sessions |
| `act/windows.py` | `_ensure_foreground()` before mouse events |
| `mcp/__init__.py` | 8 new tools, auto-classify/record integration, depth fixes |
| `act/uia.py` | **New** -- Windows UI Automation via pure ctypes COM |
| `act/recording.py` | **New** -- session recording/replay |
| `act/safety_tiers.py` | **New** -- command safety classification |

## License

MIT -- same as the original. See [LICENSE](LICENSE).

Based on [Freefall](https://github.com/walidboulanouar/freefall) by Walid Boulanouar and contributors.
