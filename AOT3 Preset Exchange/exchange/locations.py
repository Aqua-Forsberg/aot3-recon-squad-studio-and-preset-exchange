"""Read-only Windows discovery for AOT3 Preset Exchange."""

import ctypes
import os
import re
from ctypes import wintypes
from pathlib import Path


def _steam_roots():
    if os.name == "nt":
        import winreg

        # Steam writes the user's path with forward slashes on some systems.
        for hive, view, field in (
            (winreg.HKEY_CURRENT_USER, 0, "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY, "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY, "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, r"Software\Valve\Steam", 0,
                                    winreg.KEY_READ | view) as key:
                    value, kind = winreg.QueryValueEx(key, field)
                if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                    yield Path(os.path.expandvars(value))
            except OSError:
                continue
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(variable):
            yield Path(os.environ[variable]) / "Steam"


def _libraries(root):
    yield root
    for folder in ("steamapps", "config"):
        try:
            data = (root / folder / "libraryfolders.vdf").read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        # New libraries have a "path" key. Older versions used "1", "2", ...
        for path in re.findall(r'(?im)^[ \t]*"(?:path|[0-9]+)"[ \t]+"([^"\r\n]+)"', data):
            library = Path(path.replace("\\\\", "\\"))
            if library.is_absolute():
                yield library


def game_folders() -> list[Path]:
    """Prefer the full game across all Steam libraries, then list the demo."""
    roots = dict.fromkeys(path for path in _steam_roots() if path.is_absolute())
    libraries = dict.fromkeys(library for root in roots for library in _libraries(root))
    result = []
    for edition in ("AOT3", "AOT3_Demo"):
        for library in libraries:
            folder = library / "steamapps" / "common" / edition
            try:
                if (folder / (edition + ".exe")).is_file():
                    result.append(folder)
            except OSError:
                continue
    return result


def is_demo_save(folder: Path) -> bool:
    """The demo uses AUTOSAVE directly or under a profile in AOT3_Demo."""
    folder = Path(folder)
    return (folder.name.casefold() == "autosave" and
            any(p.name.casefold() == "aot3_demo" for p in folder.parents))


def save_folders() -> list[Path]:
    """Find complete manual and automatic saves under this Windows account."""
    local = os.environ.get("LOCALAPPDATA")
    if not local or not Path(local).is_absolute():
        return []
    base = Path(local) / "KoeiTecmo"
    root = base / "AOT3"
    try:
        profiles = list(root.iterdir())
    except OSError:
        profiles = []
    result = []
    for profile in profiles:
        if not re.fullmatch(r"[0-9]+", profile.name):
            continue
        try:
            slots = list(profile.iterdir())
        except OSError:
            continue
        for slot in slots:
            if not re.fullmatch(r"SAVEDATA[0-9]*|AUTOSAVE", slot.name.upper()):
                continue
            try:
                if (slot / "00000003.bin").is_file():
                    result.append(slot)
            except OSError:
                continue

    def priority(slot):
        name = slot.name.upper()
        return name != "SAVEDATA1", name == "AUTOSAVE", len(name), name, slot.parent.name

    demo = []
    for parent, subdirs, files in os.walk(base / "AOT3_Demo"):
        folder = Path(parent)
        if is_demo_save(folder):
            subdirs.clear()
            if "00000003.bin" in files:
                demo.append(folder)
    return sorted(result, key=priority) + sorted(demo)


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def _game_in_snapshot(api):
    snapshot = api.CreateToolhelp32Snapshot
    snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    snapshot.restype = wintypes.HANDLE
    first, following = api.Process32FirstW, api.Process32NextW
    first.argtypes = following.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    first.restype = following.restype = wintypes.BOOL
    close = api.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    handle = snapshot(0x2, 0)  # TH32CS_SNAPPROCESS. No game handle is opened.
    if not handle or handle == wintypes.HANDLE(-1).value:
        return True
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        if not first(handle, ctypes.byref(entry)):
            return True
        while True:
            if entry.szExeFile.casefold() == "aot3.exe":
                return True
            if not following(handle, ctypes.byref(entry)):
                return ctypes.get_last_error() != 18  # ERROR_NO_MORE_FILES
    finally:
        close(handle)


def is_running() -> bool:
    """Only allow updates after Windows confirms the process list is complete."""
    try:
        return _game_in_snapshot(ctypes.WinDLL("kernel32", use_last_error=True))
    except (AttributeError, OSError, ValueError, ctypes.ArgumentError):
        return True
