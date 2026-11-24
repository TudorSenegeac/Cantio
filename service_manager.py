"""
Cantio - Service Manager
Handles saving/loading service orders as .gps files (ZIP archives).
.gps format:
  service.json  - ordered list of songs/slides with title, slides, notes
  metadata.json - date, profile, app version
"""
import os
import json
import zipfile
from datetime import datetime

# Recent-files store
_RECENT_PATH = os.path.join(os.path.expanduser("~"), "Cantio", "recent_services.json")
_MAX_RECENT = 5


# ── Recent files ──────────────────────────────────────────────────────────────

def get_recent_files() -> list[str]:
    """Return list of recent .gps file paths (most recent first)."""
    if not os.path.exists(_RECENT_PATH):
        return []
    try:
        with open(_RECENT_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [p for p in data if os.path.exists(p)]
    except Exception:
        return []


def add_recent_file(path: str):
    """Prepend path to recent list, keep last _MAX_RECENT."""
    recent = get_recent_files()
    path = os.path.abspath(path)
    if path in recent:
        recent.remove(path)
    recent.insert(0, path)
    recent = recent[:_MAX_RECENT]
    try:
        os.makedirs(os.path.dirname(_RECENT_PATH), exist_ok=True)
        with open(_RECENT_PATH, "w", encoding="utf-8") as f:
            json.dump(recent, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def remove_recent_file(path: str):
    """Remove a specific path from recent list (e.g. if file was deleted)."""
    recent = get_recent_files()
    path = os.path.abspath(path)
    if path in recent:
        recent.remove(path)
    try:
        with open(_RECENT_PATH, "w", encoding="utf-8") as f:
            json.dump(recent, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ── Save / Load ───────────────────────────────────────────────────────────────

def save_service(path: str, items: list[dict], profile_name: str = "Default") -> int:
    """
    Save service order to a .gps file.

    items: list of dicts with keys:
        type        - "song" | "text"
        title       - display title
        slides      - list[str] slide texts
        notes       - operator notes string
        song_id     - int or None
        order       - int position (set automatically)

    Returns count of items saved.
    """
    service_items = []
    for i, item in enumerate(items):
        service_items.append({
            "order": i,
            "type": item.get("type", "song"),
            "title": item.get("title", ""),
            "slides": item.get("slides", []),
            "notes": item.get("notes", ""),
            "song_id": item.get("song_id"),
        })

    metadata = {
        "app": "Cantio",
        "version": "2.0.0",
        "profile": profile_name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "item_count": len(service_items),
    }

    if not path.endswith(".gps"):
        path += ".gps"

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("service.json", json.dumps(service_items, ensure_ascii=False, indent=2))
        zf.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2))

    add_recent_file(path)
    return len(service_items)


def save_service_tabs(path: str, tabs: list[dict], profile_name: str = "Default") -> int:
    """
    Salvează un serviciu cu FILE (tab-uri) într-un .gps.

    tabs: listă de {"name": str, "items": [item dicts]}.
    Scrie `tabs.json` (filele) ȘI `service.json` cu TOATE itemele aplatizate,
    ca versiunile vechi (care citesc doar service.json) să încarce tot serviciul.
    """
    norm_tabs = []
    flat = []
    for t in tabs:
        items = []
        for i, item in enumerate(t.get("items", [])):
            it = dict(item)          # păstrează toate câmpurile (temă, fundal etc.)
            it["order"] = i
            items.append(it)
            flat.append(dict(it, order=len(flat)))
        norm_tabs.append({"name": t.get("name", "Serviciu"), "items": items})

    metadata = {
        "app": "Cantio",
        "version": "2.1.0",
        "profile": profile_name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "item_count": len(flat),
        "tab_count": len(norm_tabs),
    }

    if not path.endswith(".gps"):
        path += ".gps"

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("tabs.json", json.dumps(norm_tabs, ensure_ascii=False, indent=2))
        zf.writestr("service.json", json.dumps(flat, ensure_ascii=False, indent=2))
        zf.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2))

    add_recent_file(path)
    return len(flat)


def load_service(path: str) -> dict:
    """
    Load a .gps service file.

    Returns dict:
        tabs     - listă de {"name", "items"}  (dacă fișierul are file)
        items    - list of item dicts          (fișier vechi, fără file)
        metadata - metadata dict
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Service file not found: {path}")

    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        metadata = {}
        if "metadata.json" in names:
            metadata = json.loads(zf.read("metadata.json").decode("utf-8"))

        # Format nou cu file (tab-uri)
        if "tabs.json" in names:
            tabs = json.loads(zf.read("tabs.json").decode("utf-8"))
            if isinstance(tabs, list):
                for t in tabs:
                    if isinstance(t, dict):
                        t.setdefault("name", "Serviciu")
                        if not isinstance(t.get("items"), list):
                            t["items"] = []
                        t["items"].sort(key=lambda x: x.get("order", 0))
                add_recent_file(path)
                return {"tabs": tabs, "metadata": metadata}

        if "service.json" not in names:
            raise ValueError("Invalid .gps file: missing service.json")
        items = json.loads(zf.read("service.json").decode("utf-8"))

    # Sort by order field
    items.sort(key=lambda x: x.get("order", 0))
    add_recent_file(path)
    return {"items": items, "metadata": metadata}


# ── Windows Registry file association ─────────────────────────────────────────

def register_file_association(exe_path: str = None) -> bool:
    """
    Register .gps extension with Windows Registry so double-clicking opens Cantio.
    exe_path: path to the Python launcher or compiled exe. Defaults to sys.executable.
    Returns True on success, False if not on Windows or insufficient permissions.
    """
    import sys
    import platform
    if platform.system() != "Windows":
        return False
    if exe_path is None:
        exe_path = sys.executable

    try:
        import winreg

        # HKCR\.gps -> "Cantio.Service"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.gps") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "Cantio.Service")

        # HKCR\Cantio.Service
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                               r"Software\Classes\Cantio.Service") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "Cantio Service File")

        # Default icon
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                               r"Software\Classes\Cantio.Service\DefaultIcon") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, f"{exe_path},0")

        # Open command
        main_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
        cmd = f'"{exe_path}" "{main_py}" "%1"'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                               r"Software\Classes\Cantio.Service\shell\open\command") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, cmd)

        return True
    except Exception:
        return False


def unregister_file_association() -> bool:
    """Remove .gps registry entries."""
    import platform
    if platform.system() != "Windows":
        return False
    try:
        import winreg

        def _del_tree(root, path):
            try:
                with winreg.OpenKey(root, path, 0, winreg.KEY_ALL_ACCESS) as key:
                    while True:
                        try:
                            subkey = winreg.EnumKey(key, 0)
                            _del_tree(root, f"{path}\\{subkey}")
                        except OSError:
                            break
                winreg.DeleteKey(root, path)
            except FileNotFoundError:
                pass

        _del_tree(winreg.HKEY_CURRENT_USER, r"Software\Classes\Cantio.Service")
        _del_tree(winreg.HKEY_CURRENT_USER, r"Software\Classes\.gps")
        return True
    except Exception:
        return False
