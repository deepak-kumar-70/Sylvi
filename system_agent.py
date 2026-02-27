"""
system_agent.py
---------------
Windows system automation for Sylvi.

Features:
  - Install apps via winget  ("install VS Code", "install Chrome")
  - Open any app by voice    ("open Spotify", "open notepad")
  - Setup full dev environment in one command
  - List installed apps
  - Kill processes by name
  - Open websites in default browser
  - Get system info (RAM, CPU, disk)
  - Run PowerShell scripts
  - Schedule tasks (Windows Task Scheduler)
  - Keyboard/mouse automation via pyautogui

Dependencies:
    pip install psutil pyautogui pygetwindow
    winget must be installed (comes with Windows 10/11)
"""

import os
import re
import sys
import time
import shutil
import subprocess
import threading
import webbrowser
from typing import Any, Dict, List, Optional

from config import C

# ------------------------------------------------------------------ #
#  OPTIONAL IMPORTS                                                    #
# ------------------------------------------------------------------ #
try:
    import psutil
    PSUTIL_OK = True
except ImportError:
    PSUTIL_OK = False

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    PYAUTOGUI_OK = True
except ImportError:
    PYAUTOGUI_OK = False

try:
    import pygetwindow as gw
    PYGETWINDOW_OK = True
except ImportError:
    PYGETWINDOW_OK = False


# ------------------------------------------------------------------ #
#  APP DATABASE                                                        #
# ------------------------------------------------------------------ #
# Maps natural names -> (winget_id, exe_name, window_keyword)
APP_DB: Dict[str, tuple] = {
    "vscode"       : ("Microsoft.VisualStudioCode", "Code.exe",         "Visual Studio Code"),
    "vs code"      : ("Microsoft.VisualStudioCode", "Code.exe",         "Visual Studio Code"),
    "visual studio code": ("Microsoft.VisualStudioCode", "Code.exe",    "Visual Studio Code"),
    "chrome"       : ("Google.Chrome",              "chrome.exe",       "Chrome"),
    "firefox"      : ("Mozilla.Firefox",            "firefox.exe",      "Firefox"),
    "discord"      : ("Discord.Discord",            "Discord.exe",      "Discord"),
    "spotify"      : ("Spotify.Spotify",            "Spotify.exe",      "Spotify"),
    "steam"        : ("Valve.Steam",                "steam.exe",        "Steam"),
    "git"          : ("Git.Git",                    "git.exe",          None),
    "python"       : ("Python.Python.3.12",         "python.exe",       None),
    "node"         : ("OpenJS.NodeJS",              "node.exe",         None),
    "nodejs"       : ("OpenJS.NodeJS",              "node.exe",         None),
    "notepad++"    : ("Notepad++.Notepad++",        "notepad++.exe",    "Notepad++"),
    "7zip"         : ("7zip.7zip",                  "7zFM.exe",         "7-Zip"),
    "vlc"          : ("VideoLAN.VLC",               "vlc.exe",          "VLC"),
    "obs"          : ("OBSProject.OBSStudio",       "obs64.exe",        "OBS"),
    "postman"      : ("Postman.Postman",            "Postman.exe",      "Postman"),
    "docker"       : ("Docker.DockerDesktop",       "Docker Desktop.exe","Docker"),
    "winrar"       : ("RARLab.WinRAR",              "WinRAR.exe",       "WinRAR"),
    "zoom"         : ("Zoom.Zoom",                  "Zoom.exe",         "Zoom"),
    "telegram"     : ("Telegram.TelegramDesktop",   "Telegram.exe",     "Telegram"),
    "whatsapp"     : ("9NKSQGP7F2NH",              "WhatsApp.exe",     "WhatsApp"),  # MS Store
    "cursor"       : ("Anysphere.Cursor",           "Cursor.exe",       "Cursor"),
    "powershell"   : (None,                         "powershell.exe",   "PowerShell"),
    "notepad"      : (None,                         "notepad.exe",      "Notepad"),
    "calculator"   : (None,                         "calc.exe",         "Calculator"),
    "explorer"     : (None,                         "explorer.exe",     "File Explorer"),
    "task manager" : (None,                         "taskmgr.exe",      "Task Manager"),
}

# Dev environment presets
DEV_PRESETS: Dict[str, List[str]] = {
    "python-dev"  : ["vscode", "python", "git"],
    "web-dev"     : ["vscode", "nodejs", "git", "chrome"],
    "full-stack"  : ["vscode", "nodejs", "python", "git", "chrome", "postman", "docker"],
    "data-science": ["vscode", "python", "git"],
    "gaming"      : ["discord", "steam", "obs", "chrome"],
}

# VS Code extensions presets
VSCODE_EXTS: Dict[str, List[str]] = {
    "python"   : ["ms-python.python", "ms-python.vscode-pylance",
                  "ms-python.debugpy", "njpwerner.autodocstring"],
    "web"      : ["esbenp.prettier-vscode", "dbaeumer.vscode-eslint",
                  "formulahendry.auto-rename-tag", "ritwickdey.LiveServer"],
    "git"      : ["eamodio.gitlens", "mhutchie.git-graph"],
    "ai"       : ["Continue.continue", "GitHub.copilot"],
    "themes"   : ["zhuangtongfa.material-theme", "PKief.material-icon-theme",
                  "GitHub.github-vscode-theme"],
    "utils"    : ["usernamehw.errorlens", "streetsidesoftware.code-spell-checker",
                  "wayou.vscode-todo-highlight", "mechatroner.rainbow-csv"],
}


# ------------------------------------------------------------------ #
#  AGENT                                                               #
# ------------------------------------------------------------------ #
class SystemAgent:
    """Windows system automation."""

    def __init__(self) -> None:
        self.winget_ok = shutil.which("winget") is not None
        if self.winget_ok:
            print(f"{C.INFO}  System     : winget detected{C.RESET}")
        else:
            print(f"{C.WARN}  System     : winget not found (Windows 10/11 required){C.RESET}")
        if PSUTIL_OK:
            print(f"{C.INFO}  System     : psutil ready (system info enabled){C.RESET}")

    # -------------------------------------------------------------- #
    #  INSTALL                                                         #
    # -------------------------------------------------------------- #
    def install(self, app_name: str) -> Dict[str, Any]:
        """Install an app via winget."""
        if not self.winget_ok:
            return {"ok": False, "error": "winget not available on this system."}

        key = app_name.lower().strip()
        entry = APP_DB.get(key)

        if entry:
            winget_id = entry[0]
            if not winget_id:
                return {"ok": False,
                        "error": f"'{app_name}' is a built-in Windows app, no install needed."}
        else:
            # Pass the name directly to winget search
            winget_id = app_name

        print(f"{C.INFO}  [INSTALL] {app_name}  ({winget_id}){C.RESET}")
        print(f"{C.DIM}  Running: winget install {winget_id}{C.RESET}")

        try:
            result = subprocess.run(
                ["winget", "install", "--id", winget_id,
                 "--accept-package-agreements", "--accept-source-agreements",
                 "--silent"],
                capture_output=False,
                text=True,
                timeout=300,
            )
            if result.returncode == 0:
                return {"ok": True,  "msg": f"Installed: {app_name}"}
            return {"ok": False, "error": f"winget returned code {result.returncode}"}
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "Install timed out (>5 min)."}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def install_multiple(self, apps: List[str]) -> List[Dict]:
        return [self.install(a) for a in apps]

    def setup_dev_env(self, preset: str) -> Dict[str, Any]:
        """Install a preset bundle of developer tools."""
        key = preset.lower().strip()
        apps = DEV_PRESETS.get(key)
        if not apps:
            available = ", ".join(DEV_PRESETS.keys())
            return {"ok": False,
                    "error": f"Unknown preset '{preset}'.  Available: {available}"}

        print(f"{C.INFO}  [DEV SETUP] Preset: {preset}  ({len(apps)} apps){C.RESET}")
        results = []
        for app in apps:
            r = self.install(app)
            results.append({"app": app, "ok": r["ok"],
                             "msg": r.get("msg", r.get("error", ""))})

        ok_count   = sum(1 for r in results if r["ok"])
        fail_count = len(results) - ok_count
        return {
            "ok"     : fail_count == 0,
            "msg"    : f"Setup complete: {ok_count} installed, {fail_count} failed.",
            "results": results,
        }

    # -------------------------------------------------------------- #
    #  VS CODE EXTENSION INSTALLER                                     #
    # -------------------------------------------------------------- #
    def install_vscode_extensions(self, preset: str) -> Dict[str, Any]:
        """Install VS Code extensions by preset name."""
        code_cmd = shutil.which("code")
        if not code_cmd:
            return {"ok": False,
                    "error": "VS Code not found in PATH.  Install VS Code first."}

        key  = preset.lower().strip()
        exts = VSCODE_EXTS.get(key)
        if not exts:
            available = ", ".join(VSCODE_EXTS.keys())
            return {"ok": False,
                    "error": f"Unknown preset '{preset}'.  Available: {available}"}

        installed = []
        failed    = []
        for ext in exts:
            r = subprocess.run(
                ["code", "--install-extension", ext, "--force"],
                capture_output=True, text=True,
            )
            if r.returncode == 0:
                installed.append(ext)
                print(f"{C.COACH}  [ok] {ext}{C.RESET}")
            else:
                failed.append(ext)
                print(f"{C.ERR}  [fail] {ext}{C.RESET}")

        return {
            "ok"       : len(failed) == 0,
            "msg"      : f"Installed {len(installed)} extensions. Failed: {len(failed)}",
            "installed": installed,
            "failed"   : failed,
        }

    def apply_vscode_settings(self, profile: str = "sylvi") -> Dict[str, Any]:
        """Write recommended VS Code settings.json."""
        settings_path = os.path.expandvars(
            r"%APPDATA%\Code\User\settings.json"
        )

        settings = {
            "editor.fontFamily"          : "'JetBrains Mono', 'Cascadia Code', Consolas",
            "editor.fontSize"            : 14,
            "editor.lineHeight"          : 1.6,
            "editor.tabSize"             : 4,
            "editor.insertSpaces"        : True,
            "editor.wordWrap"            : "on",
            "editor.minimap.enabled"     : False,
            "editor.renderWhitespace"    : "boundary",
            "editor.bracketPairColorization.enabled": True,
            "editor.formatOnSave"        : True,
            "editor.suggestSelection"    : "first",
            "terminal.integrated.fontFamily": "JetBrains Mono",
            "terminal.integrated.fontSize"  : 13,
            "workbench.colorTheme"       : "One Dark Pro",
            "workbench.iconTheme"        : "material-icon-theme",
            "workbench.startupEditor"    : "none",
            "files.autoSave"             : "afterDelay",
            "files.autoSaveDelay"        : 1000,
            "window.titleBarStyle"       : "custom",
            "editor.inlineSuggest.enabled": True,
        }

        try:
            import json
            os.makedirs(os.path.dirname(settings_path), exist_ok=True)
            # Merge with existing if present
            existing = {}
            if os.path.exists(settings_path):
                with open(settings_path) as f:
                    existing = json.load(f)
            existing.update(settings)
            with open(settings_path, "w") as f:
                json.dump(existing, f, indent=4)
            return {"ok": True, "msg": f"VS Code settings applied to {settings_path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  OPEN APPS                                                       #
    # -------------------------------------------------------------- #
    def open_app(self, app_name: str, path: Optional[str] = None) -> Dict[str, Any]:
        """Open an application by name."""
        key = app_name.lower().strip()

        if path:
            exe = path
        else:
            entry = APP_DB.get(key)
            exe   = entry[1] if entry else app_name

        try:
            if sys.platform == "win32":
                os.startfile(exe) if os.path.isabs(exe) else subprocess.Popen(
                    ["start", "", exe], shell=True
                )
            return {"ok": True, "msg": f"Opened: {app_name}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_folder(self, path: str) -> Dict[str, Any]:
        """Open a folder in Windows Explorer."""
        try:
            os.startfile(os.path.expandvars(path))
            return {"ok": True, "msg": f"Opened folder: {path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_url(self, url: str) -> Dict[str, Any]:
        """Open a URL in the default browser."""
        if not url.startswith("http"):
            url = "https://" + url
        try:
            webbrowser.open(url)
            return {"ok": True, "msg": f"Opened: {url}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_vscode(self, path: str = ".") -> Dict[str, Any]:
        """Open VS Code at a specific folder."""
        try:
            subprocess.Popen(["code", os.path.expandvars(path)])
            return {"ok": True, "msg": f"Opened VS Code: {path}"}
        except FileNotFoundError:
            return {"ok": False,
                    "error": "VS Code not found.  Install it first with /install vscode"}

    # -------------------------------------------------------------- #
    #  PROCESS MANAGEMENT                                              #
    # -------------------------------------------------------------- #
    def kill_app(self, name: str) -> Dict[str, Any]:
        """Kill a process by name."""
        key   = name.lower().strip()
        entry = APP_DB.get(key)
        exe   = entry[1] if entry else (name if name.endswith(".exe") else name + ".exe")

        if not PSUTIL_OK:
            try:
                subprocess.run(["taskkill", "/f", "/im", exe], capture_output=True)
                return {"ok": True, "msg": f"Killed: {exe}"}
            except Exception as e:
                return {"ok": False, "error": str(e)}

        killed = 0
        for proc in psutil.process_iter(["name"]):
            if proc.info["name"] and proc.info["name"].lower() == exe.lower():
                proc.terminate()
                killed += 1
        if killed:
            return {"ok": True,  "msg": f"Killed {killed} instance(s) of {exe}"}
        return {"ok": False, "error": f"No running process named {exe}"}

    def list_running(self, filter_name: str = "") -> str:
        """List running processes, optionally filtered."""
        if not PSUTIL_OK:
            return "psutil not installed.  Run: pip install psutil"
        procs = []
        for p in psutil.process_iter(["name", "pid", "memory_info"]):
            try:
                name = p.info["name"] or ""
                if filter_name.lower() in name.lower():
                    mem_mb = p.info["memory_info"].rss // 1_048_576
                    procs.append(f"  {name:<30} PID {p.info['pid']}   {mem_mb} MB")
            except Exception:
                continue
        return "\n".join(procs[:40]) if procs else "No matching processes."

    # -------------------------------------------------------------- #
    #  SYSTEM INFO                                                     #
    # -------------------------------------------------------------- #
    def sysinfo_full(self) -> str:
        if not PSUTIL_OK:
            return "psutil not installed.  Run: pip install psutil"
        cpu  = psutil.cpu_percent(interval=1)
        ram  = psutil.virtual_memory()
        disk = psutil.disk_usage("C:\\")
        lines = [
            f"CPU usage    : {cpu}%",
            f"RAM          : {ram.used // 1_048_576} MB used / {ram.total // 1_048_576} MB total  ({ram.percent}%)",
            f"Disk C:      : {disk.used // 1_073_741_824:.1f} GB used / {disk.total // 1_073_741_824:.1f} GB total  ({disk.percent}%)",
        ]
        try:
            import platform
            lines.insert(0, f"OS           : {platform.system()} {platform.release()} {platform.version()}")
        except Exception:
            pass
        return "\n".join(lines)

    # -------------------------------------------------------------- #
    #  POWERSHELL                                                      #
    # -------------------------------------------------------------- #
    def run_powershell(self, command: str,
                       as_admin: bool = False) -> Dict[str, Any]:
        """Run a PowerShell command."""
        try:
            if as_admin:
                cmd = ["powershell", "-Command",
                       f"Start-Process powershell -ArgumentList '-Command {command}' -Verb RunAs"]
            else:
                cmd = ["powershell", "-ExecutionPolicy", "Bypass",
                       "-Command", command]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            return {
                "ok"    : result.returncode == 0,
                "stdout": result.stdout.strip(),
                "stderr": result.stderr.strip(),
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  GUI AUTOMATION                                                  #
    # -------------------------------------------------------------- #
    def type_text(self, text: str, delay: float = 0.05) -> Dict[str, Any]:
        """Type text at cursor position."""
        if not PYAUTOGUI_OK:
            return {"ok": False,
                    "error": "pyautogui not installed.  Run: pip install pyautogui"}
        try:
            time.sleep(1)
            pyautogui.typewrite(text, interval=delay)
            return {"ok": True, "msg": f"Typed: {text[:40]}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def hotkey(self, *keys: str) -> Dict[str, Any]:
        """Press a keyboard shortcut.  e.g. hotkey('ctrl','c')"""
        if not PYAUTOGUI_OK:
            return {"ok": False, "error": "pyautogui not installed."}
        try:
            pyautogui.hotkey(*keys)
            return {"ok": True, "msg": f"Hotkey: {'+'.join(keys)}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def screenshot(self, save_path: str = "screenshot.png") -> Dict[str, Any]:
        """Take a screenshot."""
        if not PYAUTOGUI_OK:
            return {"ok": False, "error": "pyautogui not installed."}
        try:
            img = pyautogui.screenshot()
            img.save(save_path)
            return {"ok": True, "msg": f"Screenshot saved: {save_path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}