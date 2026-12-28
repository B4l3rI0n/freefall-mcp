"""Windows UI Automation bridge — pure ctypes, no third-party packages.

Reads the accessibility tree of any window and provides semantic
element targeting (click by role:name instead of pixel coordinates).
Uses GetCurrentPropertyValue via the COM vtable for all property reads.
"""

import ctypes
import ctypes.wintypes as w
from ctypes import HRESULT, POINTER, byref, c_int, c_double, c_void_p, c_ushort, c_ubyte, Structure, cast, wstring_at
from dataclasses import dataclass
from typing import Optional
import sys

if sys.platform != "win32":
    raise ImportError("uia module is Windows-only")

ole32 = ctypes.windll.ole32
oleaut32 = ctypes.windll.oleaut32
oleaut32.SysFreeString.argtypes = [c_void_p]
oleaut32.SysFreeString.restype = None
user32 = ctypes.windll.user32

CLSCTX_INPROC_SERVER = 0x1
S_OK = 0

VT_I4 = 3
VT_R8 = 5
VT_BSTR = 8
VT_BOOL = 11
VT_R8_ARRAY = 0x2005


class GUID(Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8),
    ]


class VARIANT(Structure):
    _fields_ = [
        ("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
        ("data", c_ubyte * 16),
    ]


def _guid(s: str) -> GUID:
    g = GUID()
    ole32.CLSIDFromString(s, byref(g))
    return g


CLSID_CUIAutomation = _guid("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
IID_IUIAutomation = _guid("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")

UIA_NamePropertyId = 30005
UIA_ControlTypePropertyId = 30003
UIA_BoundingRectanglePropertyId = 30001
UIA_IsEnabledPropertyId = 30010
UIA_AutomationIdPropertyId = 30011
UIA_ClassNamePropertyId = 30012
UIA_IsOffscreenPropertyId = 30022

TreeScope_Children = 0x2

CONTROL_TYPES = {
    50000: "button", 50001: "calendar", 50002: "checkbox", 50003: "combobox",
    50004: "edit", 50005: "hyperlink", 50006: "image", 50007: "listitem",
    50008: "list", 50009: "menu", 50010: "menubar", 50011: "menuitem",
    50012: "progressbar", 50013: "radiobutton", 50014: "scrollbar",
    50015: "slider", 50016: "spinner", 50017: "statusbar", 50018: "tab",
    50019: "tabitem", 50020: "text", 50021: "toolbar", 50022: "tooltip",
    50023: "tree", 50024: "treeitem", 50025: "custom", 50026: "group",
    50027: "thumb", 50028: "datagrid", 50029: "dataitem", 50030: "document",
    50031: "splitbutton", 50032: "window", 50033: "pane", 50034: "header",
    50035: "headeritem", 50036: "table", 50037: "titlebar", 50038: "separator",
}


def _vtcall(ptr, index, restype, *argtypes_and_args):
    argtypes = [argtypes_and_args[i] for i in range(0, len(argtypes_and_args), 2)]
    args = [argtypes_and_args[i] for i in range(1, len(argtypes_and_args), 2)]
    vtable = cast(ptr, POINTER(POINTER(c_void_p)))[0]
    proto = ctypes.CFUNCTYPE(restype, c_void_p, *argtypes)
    return proto(vtable[index])(ptr, *args)


def _release(ptr):
    if ptr:
        _vtcall(ptr, 2, ctypes.c_ulong)


def _get_prop(el_ptr, prop_id) -> VARIANT:
    var = VARIANT()
    _vtcall(el_ptr, 10, HRESULT, c_int, prop_id, POINTER(VARIANT), byref(var))
    return var


def _var_str(var: VARIANT) -> str:
    if var.vt == VT_BSTR:
        bstr_ptr = cast(var.data, POINTER(c_void_p))[0]
        if bstr_ptr:
            s = wstring_at(bstr_ptr)
            oleaut32.SysFreeString(bstr_ptr)
            return s
    return ""


def _var_int(var: VARIANT) -> int:
    if var.vt == VT_I4:
        return cast(var.data, POINTER(c_int))[0]
    return 0


def _var_bool(var: VARIANT) -> bool:
    if var.vt == VT_BOOL:
        return bool(cast(var.data, POINTER(ctypes.c_short))[0])
    return False


def _var_doubles(var: VARIANT) -> list[float]:
    if var.vt != VT_R8_ARRAY:
        return []
    sa_ptr = cast(var.data, POINTER(c_void_p))[0]
    if not sa_ptr:
        return []

    class SAFEARRAY(Structure):
        _fields_ = [
            ("cDims", ctypes.c_ushort), ("fFeatures", ctypes.c_ushort),
            ("cbElements", ctypes.c_ulong), ("cLocks", ctypes.c_ulong),
            ("pvData", c_void_p),
            ("rgsabound_cElements", ctypes.c_ulong),
            ("rgsabound_lLbound", ctypes.c_long),
        ]

    sa = cast(sa_ptr, POINTER(SAFEARRAY)).contents
    count = sa.rgsabound_cElements
    if count < 4 or not sa.pvData:
        return []
    arr = (c_double * count).from_address(sa.pvData)
    return list(arr)


_uia_ptr = None


def _get_uia() -> c_void_p:
    global _uia_ptr
    if _uia_ptr is not None:
        return _uia_ptr
    ole32.CoInitializeEx(None, 0)
    ptr = c_void_p()
    hr = ole32.CoCreateInstance(
        byref(CLSID_CUIAutomation), None, CLSCTX_INPROC_SERVER,
        byref(IID_IUIAutomation), byref(ptr),
    )
    if hr != S_OK:
        raise OSError(f"CoCreateInstance failed: 0x{hr & 0xFFFFFFFF:08X}")
    _uia_ptr = ptr
    return ptr


@dataclass
class UIElement:
    ref: int
    role: str
    name: str
    x: int
    y: int
    width: int
    height: int
    enabled: bool = True
    automation_id: str = ""
    class_name: str = ""

    @property
    def center_x(self):
        return self.x + self.width // 2

    @property
    def center_y(self):
        return self.y + self.height // 2

    def to_dict(self):
        d = {
            "ref": self.ref, "role": self.role, "name": self.name,
            "bounds": {"x": self.x, "y": self.y, "w": self.width, "h": self.height},
            "center": {"x": self.center_x, "y": self.center_y},
            "enabled": self.enabled,
        }
        if self.automation_id:
            d["automationId"] = self.automation_id
        if self.class_name:
            d["className"] = self.class_name
        return d


_registry: dict[int, c_void_p] = {}
_next_ref = [1]


def _register(el_ptr) -> int:
    ref = _next_ref[0]
    _next_ref[0] += 1
    _vtcall(el_ptr, 1, ctypes.c_ulong)  # AddRef
    _registry[ref] = el_ptr
    return ref


def clear_registry():
    for ptr in _registry.values():
        try:
            _release(ptr)
        except Exception:
            pass
    _registry.clear()
    _next_ref[0] = 1


def _read_props(el_ptr) -> Optional[UIElement]:
    try:
        offscreen = _var_bool(_get_prop(el_ptr, UIA_IsOffscreenPropertyId))
        if offscreen:
            return None
        name = _var_str(_get_prop(el_ptr, UIA_NamePropertyId))
        ct = _var_int(_get_prop(el_ptr, UIA_ControlTypePropertyId))
        role = CONTROL_TYPES.get(ct, f"control({ct})")
        bounds = _var_doubles(_get_prop(el_ptr, UIA_BoundingRectanglePropertyId))
        if len(bounds) < 4:
            return None
        x, y, bw, bh = int(bounds[0]), int(bounds[1]), int(bounds[2]), int(bounds[3])
        if bw <= 0 or bh <= 0:
            return None
        enabled = _var_bool(_get_prop(el_ptr, UIA_IsEnabledPropertyId))
        aid = _var_str(_get_prop(el_ptr, UIA_AutomationIdPropertyId))
        cn = _var_str(_get_prop(el_ptr, UIA_ClassNamePropertyId))
        ref = _register(el_ptr)
        return UIElement(
            ref=ref, role=role, name=name,
            x=x, y=y, width=bw, height=bh,
            enabled=enabled, automation_id=aid, class_name=cn,
        )
    except Exception:
        return None


def read_tree(hwnd: int | None = None, max_depth: int = 4,
              max_elements: int = 150) -> list[UIElement]:
    clear_registry()
    uia = _get_uia()
    if hwnd is None:
        hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return []
    root = c_void_p()
    hr = _vtcall(uia, 6, HRESULT, c_void_p, hwnd, POINTER(c_void_p), byref(root))
    if hr != S_OK or not root:
        return []
    cond = c_void_p()
    _vtcall(uia, 21, HRESULT, POINTER(c_void_p), byref(cond))
    elements: list[UIElement] = []

    def walk(el_ptr, depth):
        if len(elements) >= max_elements:
            return
        parsed = _read_props(el_ptr)
        if parsed is not None:
            elements.append(parsed)
        if depth >= max_depth:
            return
        arr = c_void_p()
        try:
            hr = _vtcall(el_ptr, 6, HRESULT,
                         c_int, TreeScope_Children, c_void_p, cond,
                         POINTER(c_void_p), byref(arr))
        except Exception:
            return
        if hr != S_OK or not arr:
            return
        length = c_int()
        _vtcall(arr, 3, HRESULT, POINTER(c_int), byref(length))
        for i in range(length.value):
            if len(elements) >= max_elements:
                break
            child = c_void_p()
            _vtcall(arr, 4, HRESULT, c_int, i, POINTER(c_void_p), byref(child))
            if child:
                walk(child, depth + 1)
                _release(child)
        _release(arr)

    walk(root, 0)
    _release(root)
    _release(cond)
    return elements


def find_elements(role: str | None = None, name: str | None = None,
                  hwnd: int | None = None, max_depth: int = 4) -> list[UIElement]:
    tree = read_tree(hwnd, max_depth=max_depth, max_elements=300)
    results = []
    for el in tree:
        if role and role.lower() not in el.role.lower():
            continue
        if name and name.lower() not in el.name.lower():
            continue
        results.append(el)
    return results


def element_center_screen(ref: int) -> tuple[int, int] | None:
    el_ptr = _registry.get(ref)
    if el_ptr is None:
        return None
    try:
        bounds = _var_doubles(_get_prop(el_ptr, UIA_BoundingRectanglePropertyId))
        if len(bounds) < 4:
            return None
        cx = int(bounds[0] + bounds[2] / 2)
        cy = int(bounds[1] + bounds[3] / 2)
        return (cx, cy)
    except Exception:
        return None


def screen_to_jpeg(sx: int, sy: int, scale: float = 1.5) -> tuple[int, int]:
    return (int(sx / scale), int(sy / scale))
