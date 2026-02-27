"""
file_manager.py
---------------
Full file-system CRUD: create, read, edit, append,
delete, rename, copy, list, grep, clipboard, project scan.

All paths are resolved relative to os.getcwd() if not absolute.
"""

import os
import re
import sys
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import C, CODE_EXT_MAP, READABLE_EXTS


class FileManager:
    """File and folder operations."""

    # -------------------------------------------------------------- #
    #  PATH RESOLUTION                                                 #
    # -------------------------------------------------------------- #
    def resolve(self, path: str) -> Path:
        p = Path(path).expanduser()
        return p if p.is_absolute() else (Path(os.getcwd()) / p).resolve()

    # -------------------------------------------------------------- #
    #  CREATE                                                          #
    # -------------------------------------------------------------- #
    def create_file(self, path: str, content: str = "",
                    overwrite: bool = False) -> Dict[str, Any]:
        try:
            p = self.resolve(path)
            if p.exists() and not overwrite:
                return {
                    "ok"   : False,
                    "error": f"File already exists: {p}  (use overwrite=True)",
                }
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(p),
                    "msg": f"Created: {p}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def create_folder(self, path: str) -> Dict[str, Any]:
        try:
            p = self.resolve(path)
            p.mkdir(parents=True, exist_ok=True)
            return {"ok": True, "path": str(p),
                    "msg": f"Folder created: {p}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  READ                                                            #
    # -------------------------------------------------------------- #
    def read_file(self, path: str) -> Dict[str, Any]:
        try:
            p = self.resolve(path)
            if not p.exists():
                # search recursively from cwd
                matches = list(Path(os.getcwd()).rglob(Path(path).name))
                if matches:
                    p = matches[0]
                else:
                    return {"ok": False, "error": f"File not found: {path}"}
            if p.is_dir():
                return {"ok": False,
                        "error": f"{path} is a directory.  Use /ls to list it."}

            content = p.read_text(encoding="utf-8", errors="replace")
            lines   = content.count("\n") + 1
            return {
                "ok"          : True,
                "path"        : str(p),
                "name"        : p.name,
                "language"    : CODE_EXT_MAP.get(p.suffix.lower(), "Unknown"),
                "lines"       : lines,
                "size_kb"     : round(p.stat().st_size / 1024, 2),
                "content"     : content[:10_000],
                "full_content": content,
                "truncated"   : len(content) > 10_000,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  EDIT - find & replace                                          #
    # -------------------------------------------------------------- #
    def edit_replace(self, path: str, old: str, new: str) -> Dict[str, Any]:
        """Replace the first occurrence of `old` with `new`."""
        r = self.read_file(path)
        if not r["ok"]:
            return r
        content = r["full_content"]
        if old not in content:
            return {
                "ok"   : False,
                "error": f"Text not found in {path}:\n  '{old[:80]}'",
            }
        total    = content.count(old)
        new_text = content.replace(old, new, 1)
        p        = self.resolve(path)
        p.write_text(new_text, encoding="utf-8")
        return {
            "ok" : True,
            "path": str(p),
            "msg": f"Replaced 1 occurrence ({total} found). File saved.",
        }

    # -------------------------------------------------------------- #
    #  EDIT - overwrite                                               #
    # -------------------------------------------------------------- #
    def overwrite_file(self, path: str, content: str) -> Dict[str, Any]:
        return self.create_file(path, content, overwrite=True)

    # -------------------------------------------------------------- #
    #  APPEND                                                          #
    # -------------------------------------------------------------- #
    def append_file(self, path: str, content: str) -> Dict[str, Any]:
        try:
            p = self.resolve(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(content)
            return {"ok": True, "path": str(p),
                    "msg": f"Appended {len(content)} chars to {p.name}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  DELETE                                                          #
    # -------------------------------------------------------------- #
    def delete_file(self, path: str) -> Dict[str, Any]:
        try:
            p = self.resolve(path)
            if not p.exists():
                return {"ok": False, "error": f"Not found: {p}"}
            if p.is_dir():
                return {"ok": False,
                        "error": f"{p} is a directory.  Use /rmdir."}
            p.unlink()
            return {"ok": True, "msg": f"Deleted: {p}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def delete_folder(self, path: str, force: bool = False) -> Dict[str, Any]:
        try:
            p = self.resolve(path)
            if not p.exists():
                return {"ok": False, "error": f"Folder not found: {p}"}
            if not p.is_dir():
                return {"ok": False,
                        "error": f"{p} is a file.  Use /delete."}
            if force:
                shutil.rmtree(p)
                return {"ok": True, "msg": f"Deleted folder (with contents): {p}"}
            p.rmdir()  # raises OSError if non-empty
            return {"ok": True, "msg": f"Deleted empty folder: {p}"}
        except OSError:
            return {
                "ok"   : False,
                "error": "Folder is not empty.  Add -f flag to force delete.",
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  RENAME / MOVE                                                   #
    # -------------------------------------------------------------- #
    def rename(self, src: str, dst: str) -> Dict[str, Any]:
        try:
            s = self.resolve(src)
            d = self.resolve(dst)
            if not s.exists():
                return {"ok": False, "error": f"Source not found: {s}"}
            d.parent.mkdir(parents=True, exist_ok=True)
            s.rename(d)
            return {"ok": True, "msg": f"Renamed: {s.name}  ->  {d.name}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  COPY                                                            #
    # -------------------------------------------------------------- #
    def copy(self, src: str, dst: str) -> Dict[str, Any]:
        try:
            s = self.resolve(src)
            d = self.resolve(dst)
            if not s.exists():
                return {"ok": False, "error": f"Source not found: {s}"}
            d.parent.mkdir(parents=True, exist_ok=True)
            if s.is_dir():
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
            return {"ok": True, "msg": f"Copied: {s.name}  ->  {d}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  LIST DIRECTORY                                                  #
    # -------------------------------------------------------------- #
    def list_dir(self, path: str = ".", recursive: bool = False,
                 show_hidden: bool = False) -> Dict[str, Any]:
        try:
            p = self.resolve(path)
            if not p.exists():
                return {"ok": False, "error": f"Directory not found: {p}"}
            if not p.is_dir():
                return {"ok": False, "error": f"{p} is a file, not a directory."}

            _IGNORE = {
                ".git", "__pycache__", "node_modules",
                ".venv", "venv", "dist", "build",
            }
            items: List[Dict[str, Any]] = []
            iterator = p.rglob("*") if recursive else p.iterdir()

            for fp in sorted(iterator):
                if not show_hidden and fp.name.startswith("."):
                    continue
                if any(ign in fp.parts for ign in _IGNORE):
                    continue
                items.append({
                    "name"   : str(fp.relative_to(p)) if recursive else fp.name,
                    "type"   : "dir" if fp.is_dir() else "file",
                    "size_kb": round(fp.stat().st_size / 1024, 1) if fp.is_file() else 0,
                    "ext"    : fp.suffix,
                })

            dirs  = [i for i in items if i["type"] == "dir"]
            files = [i for i in items if i["type"] == "file"]
            return {
                "ok"   : True,
                "path" : str(p),
                "dirs" : dirs,
                "files": files,
                "total": len(items),
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  GREP                                                            #
    # -------------------------------------------------------------- #
    def grep(self, pattern: str, path: str = ".",
             recursive: bool = True) -> List[Dict[str, Any]]:
        """Search for a text pattern across readable files."""
        results: List[Dict[str, Any]] = []
        try:
            p     = self.resolve(path)
            files = p.rglob("*") if recursive else p.iterdir()
            for fp in sorted(files):
                if fp.is_file() and fp.suffix.lower() in READABLE_EXTS:
                    try:
                        content = fp.read_text(encoding="utf-8", errors="replace")
                        for i, line in enumerate(content.splitlines(), 1):
                            if pattern.lower() in line.lower():
                                results.append({
                                    "file": str(fp.relative_to(p)),
                                    "line": i,
                                    "text": line.strip(),
                                })
                    except Exception:
                        continue
        except Exception:
            pass
        return results[:50]

    # -------------------------------------------------------------- #
    #  CLIPBOARD                                                       #
    # -------------------------------------------------------------- #
    def get_clipboard(self) -> Optional[str]:
        try:
            if sys.platform == "darwin":
                return subprocess.check_output(["pbpaste"]).decode(errors="replace")
            if sys.platform.startswith("linux"):
                for cmd in (
                    ["xclip", "-selection", "clipboard", "-o"],
                    ["xsel", "--clipboard", "--output"],
                ):
                    try:
                        return subprocess.check_output(cmd).decode(errors="replace")
                    except Exception:
                        continue
            if sys.platform == "win32":
                import tkinter as tk
                root = tk.Tk()
                root.withdraw()
                return root.clipboard_get()
        except Exception:
            pass
        return None

    # -------------------------------------------------------------- #
    #  PROJECT SCAN                                                    #
    # -------------------------------------------------------------- #
    def scan_project(self, dirpath: str = ".",
                     max_files: int = 80) -> Dict[str, Any]:
        """Scan a project directory and group files by language."""
        _IGNORE = {
            ".git", "__pycache__", "node_modules",
            ".venv", "venv", "dist", "build", ".next",
        }
        try:
            p     = self.resolve(dirpath)
            files = []
            for fp in sorted(p.rglob("*")):
                if any(ign in fp.parts for ign in _IGNORE):
                    continue
                if fp.is_file() and fp.suffix.lower() in CODE_EXT_MAP:
                    files.append({
                        "path"   : str(fp.relative_to(p)),
                        "lang"   : CODE_EXT_MAP.get(fp.suffix.lower(), ""),
                        "size_kb": round(fp.stat().st_size / 1024, 1),
                    })
                if len(files) >= max_files:
                    break

            by_lang: Dict[str, List[str]] = {}
            for f in files:
                by_lang.setdefault(f["lang"], []).append(f["path"])

            return {
                "ok"     : True,
                "dir"    : str(p),
                "files"  : files,
                "by_lang": by_lang,
                "count"  : len(files),
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}