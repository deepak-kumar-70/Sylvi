"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          SYLVI — Multi-Agent AI Life Assistant v3.0                         ║
║                                                                              ║
║  🌐 Search: LangChain DuckDuckGo (primary) + HTML fallback                 ║
║  🗂️  Files: Create / Read / Edit / Delete files & folders                  ║
║  🔊 Voice: Faster TTS with streaming + +10% speech rate                    ║
║  💻 Code: VS Code aware, clipboard, project scan                            ║
║  📅 Life: Weather, reminders, calculator, conversions                       ║
╚══════════════════════════════════════════════════════════════════════════════╝

INSTALL:
  pip install langchain-groq langchain langchain-community duckduckgo-search
  pip install requests beautifulsoup4
  pip install edge-tts pygame
  pip install openai-whisper sounddevice numpy   # best STT
  pip install SpeechRecognition pyaudio          # fallback STT
  pip install python-dotenv gtts

.env:
  GROQ_API_KEY=your_key_here
"""

# ── Standard Library ──
import os, sys, json, time, re, asyncio, threading, tempfile, subprocess
import wave, shutil, glob, socket
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from urllib.parse import quote_plus
from urllib.request import urlopen, Request

# ── .env ──
from dotenv import load_dotenv
load_dotenv()

# ── LangChain + Groq ──
try:
    from langchain_groq import ChatGroq
    from langchain.schema import HumanMessage, SystemMessage, AIMessage
    LANGCHAIN_OK = True
except ImportError:
    print("❌ pip install langchain-groq langchain"); sys.exit(1)

# ── LangChain DuckDuckGo (best search) ──
try:
    from langchain_community.tools import DuckDuckGoSearchResults
    from langchain_community.utilities import DuckDuckGoSearchAPIWrapper
    DDG_LC_OK = True
except ImportError:
    DDG_LC_OK = False

# ── duckduckgo-search direct (fast alternative) ──
try:
    from duckduckgo_search import DDGS
    DDGS_OK = True
except ImportError:
    DDGS_OK = False

# ── BeautifulSoup ──
try:
    from bs4 import BeautifulSoup
    BS4_OK = True
except ImportError:
    BS4_OK = False

# ── Requests ──
try:
    import requests as req_lib
    REQUESTS_OK = True
except ImportError:
    REQUESTS_OK = False

# ── TTS ──
try:
    import edge_tts
    EDGE_TTS_OK = True
except ImportError:
    EDGE_TTS_OK = False

try:
    from gtts import gTTS
    GTTS_OK = True
except ImportError:
    GTTS_OK = False

# ── STT ──
try:
    import speech_recognition as sr
    SR_OK = True
except ImportError:
    SR_OK = False

try:
    import whisper as openai_whisper
    WHISPER_OK = True
except ImportError:
    WHISPER_OK = False

# ── Audio ──
try:
    import sounddevice as sd
    import numpy as np
    SD_OK = True
except ImportError:
    SD_OK = False

try:
    import pygame
    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=256)  # smaller buffer = faster
    PYGAME_OK = True
except Exception:
    PYGAME_OK = False


# ─────────────────────────────────────────────
# COLORS
# ─────────────────────────────────────────────
class C:
    RESET="\033[0m"; BOLD="\033[1m"; DIM="\033[2m"
    SYLVI="\033[95m"; USER="\033[96m"; COACH="\033[92m"
    WARN="\033[93m";  ERR="\033[91m";  INFO="\033[94m"
    MIC="\033[93m";   HDR="\033[35m";  WEB="\033[36m"
    CODE="\033[32m";  LIFE="\033[33m"; FILE="\033[34m"
    GREEN="\033[32m"; CYAN="\033[36m"


# ─────────────────────────────────────────────
# SYSTEM PROMPTS
# ─────────────────────────────────────────────
MAIN_SYSTEM = """You are Sylvi, a warm, intelligent multi-agent AI life assistant.
You help with: web search, code review, file management, daily life queries, and English practice.
Be natural, friendly, concise (2-4 sentences). Ask follow-up questions to keep conversation alive."""

COACH_SYSTEM = """You are a professional communication coach.
Analyze: ✅ What's good | 📝 Grammar fixes | 💡 Better phrasing | 🎯 Next tip.
Be warm, specific, and encouraging. Keep it brief."""

CODE_SYSTEM = """You are an expert software engineer and code reviewer.
Given code: identify language/purpose, find bugs/anti-patterns/security issues,
suggest improvements WITH corrected code examples, explain WHY changes help.
Be practical and educational. Use code blocks."""

WEB_SYSTEM = """You are a web research assistant. Given search results or page content:
- Extract key information relevant to the user's query
- Summarize clearly and concisely in 3-5 sentences
- Highlight important facts, numbers, dates
- Be direct and informative"""

DAILY_SYSTEM = """You are a helpful daily life assistant.
Help with: calculations, conversions, general knowledge, planning, advice, recipes,
health tips, travel, how-to guides, productivity. Be direct and practical."""

FILE_SYSTEM = """You are a file analysis assistant.
Summarize file contents clearly. For code: explain purpose and suggest improvements.
For text/docs: extract key points. For data: describe structure. Be thorough but concise."""

ROLEPLAY_SYSTEM = """You are Sylvi playing a character in an English practice roleplay.
Stay in character, model good English. After every 3 exchanges add a [coaching tip in brackets]."""


# ─────────────────────────────────────────────
# SEARCH ENGINE  (3-tier: LangChain DDG → DDGS → HTML scrape)
# ─────────────────────────────────────────────
class SearchEngine:
    """
    Tier 1: LangChain DuckDuckGoSearchResults  (richest, structured)
    Tier 2: duckduckgo-search DDGS             (fast, reliable)
    Tier 3: HTML scrape fallback               (always works)
    """

    def __init__(self):
        self.tier = 0
        self._ddg_lc = None
        self._ddgs = None

        if DDG_LC_OK:
            try:
                wrapper = DuckDuckGoSearchAPIWrapper(max_results=6, region="wt-wt",
                                                     safesearch="moderate", time="y")
                self._ddg_lc = DuckDuckGoSearchResults(api_wrapper=wrapper,
                                                        output_format="list")
                self.tier = 1
                print(f"{C.WEB}🔍 Search    : LangChain DuckDuckGo (Tier 1){C.RESET}")
            except Exception:
                pass

        if self.tier == 0 and DDGS_OK:
            self.tier = 2
            print(f"{C.WEB}🔍 Search    : duckduckgo-search DDGS (Tier 2){C.RESET}")

        if self.tier == 0:
            self.tier = 3
            print(f"{C.WARN}🔍 Search    : HTML scraper fallback (Tier 3){C.RESET}")

    def search(self, query: str, max_results: int = 5) -> List[Dict]:
        """Returns list of {title, url, snippet}"""
        if self.tier == 1:
            return self._search_lc(query, max_results)
        elif self.tier == 2:
            return self._search_ddgs(query, max_results)
        else:
            return self._search_html(query, max_results)

    def _search_lc(self, query: str, n: int) -> List[Dict]:
        try:
            raw = self._ddg_lc.run(query)
            # LangChain returns a list of dicts with snippet/title/link
            results = []
            if isinstance(raw, list):
                for r in raw[:n]:
                    results.append({
                        "title":   r.get("title", ""),
                        "url":     r.get("link",  r.get("url", "")),
                        "snippet": r.get("snippet", r.get("body", ""))
                    })
            elif isinstance(raw, str):
                # Fallback parse if string returned
                for line in raw.split("\n")[:n*3]:
                    if "http" in line:
                        results.append({"title": line[:60], "url": "", "snippet": line})
            return results if results else self._search_ddgs(query, n)
        except Exception:
            return self._search_ddgs(query, n)

    def _search_ddgs(self, query: str, n: int) -> List[Dict]:
        try:
            with DDGS() as ddgs:
                hits = list(ddgs.text(query, max_results=n, region="wt-wt",
                                       safesearch="moderate"))
            return [{"title": h.get("title",""), "url": h.get("href",""),
                     "snippet": h.get("body","")} for h in hits]
        except Exception:
            return self._search_html(query, n)

    def _search_html(self, query: str, n: int) -> List[Dict]:
        """DuckDuckGo HTML scrape — no API key ever needed."""
        try:
            q = quote_plus(query)
            url = f"https://html.duckduckgo.com/html/?q={q}"
            headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
            if REQUESTS_OK:
                html = req_lib.get(url, headers=headers, timeout=8).text
            else:
                r = Request(url, headers=headers)
                with urlopen(r, timeout=8) as resp:
                    html = resp.read().decode("utf-8", errors="ignore")
            results = []
            if BS4_OK:
                soup = BeautifulSoup(html, "html.parser")
                for div in soup.find_all("div", class_="result__body")[:n]:
                    a    = div.find("a", class_="result__a")
                    snip = div.find("a", class_="result__snippet")
                    if a:
                        results.append({"title": a.get_text(strip=True),
                                        "url":   a.get("href",""),
                                        "snippet": snip.get_text(strip=True) if snip else ""})
            else:
                titles = re.findall(r'class="result__a"[^>]*>([^<]+)', html)
                urls   = re.findall(r'href="(https?://[^"]+)"', html)
                for t, u in zip(titles[:n], urls[:n]):
                    results.append({"title": t, "url": u, "snippet": ""})
            return results or [{"title":"No results","url":"","snippet":""}]
        except Exception as e:
            return [{"title":"Search error","url":"","snippet":str(e)}]

    def fetch_url(self, url: str, timeout: int = 8) -> Dict[str, Any]:
        """Fetch and parse a URL into clean text."""
        try:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                      "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
                       "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8"}
            if REQUESTS_OK:
                resp = req_lib.get(url, headers=headers, timeout=timeout)
                html, status = resp.text, resp.status_code
            else:
                rq = Request(url, headers=headers)
                with urlopen(rq, timeout=timeout) as r:
                    html, status = r.read().decode("utf-8", errors="ignore"), r.status

            title, text = self._parse_html(html, url)
            return {"ok": True, "url": url, "title": title,
                    "text": text[:6000], "status": status}
        except Exception as e:
            return {"ok": False, "url": url, "error": str(e), "text": ""}

    def _parse_html(self, html: str, url: str = "") -> Tuple[str, str]:
        if BS4_OK:
            soup = BeautifulSoup(html, "html.parser")
            title = (soup.title.string or url).strip()
            for tag in soup(["script","style","nav","header","footer",
                              "aside","form","iframe","noscript"]):
                tag.decompose()
            lines = [l.strip() for l in soup.get_text("\n").splitlines() if l.strip()]
            return title, "\n".join(lines)
        title_m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
        title = title_m.group(1).strip() if title_m else url
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()
        return title, text


# ─────────────────────────────────────────────
# FILE MANAGER  (create/read/edit/delete/list files & folders)
# ─────────────────────────────────────────────
class FileManager:
    """Full file system operations: create, read, edit, delete, list."""

    CODE_EXTS = {
        ".py":"Python",".js":"JavaScript",".ts":"TypeScript",".jsx":"React JSX",
        ".tsx":"React TSX",".html":"HTML",".css":"CSS",".java":"Java",
        ".cpp":"C++",".c":"C",".go":"Go",".rs":"Rust",".php":"PHP",
        ".rb":"Ruby",".swift":"Swift",".kt":"Kotlin",".sh":"Shell",
        ".sql":"SQL",".json":"JSON",".yaml":"YAML",".yml":"YAML",
        ".md":"Markdown",".txt":"Text",".env":"Env Config",
        ".toml":"TOML",".xml":"XML",".csv":"CSV",".log":"Log",
    }
    READABLE = set(CODE_EXTS.keys())

    # ── RESOLVE ──
    def resolve(self, path: str) -> Path:
        p = Path(path).expanduser()
        if p.is_absolute():       return p
        return (Path(os.getcwd()) / p).resolve()

    # ── CREATE FILE ──
    def create_file(self, path: str, content: str = "", overwrite: bool = False) -> Dict:
        try:
            p = self.resolve(path)
            if p.exists() and not overwrite:
                return {"ok": False, "error": f"File already exists: {p}. Use overwrite=True."}
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(p), "size": len(content),
                    "msg": f"✅ Created: {p}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── CREATE FOLDER ──
    def create_folder(self, path: str) -> Dict:
        try:
            p = self.resolve(path)
            p.mkdir(parents=True, exist_ok=True)
            return {"ok": True, "path": str(p), "msg": f"✅ Folder created: {p}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── READ FILE ──
    def read_file(self, path: str) -> Dict:
        try:
            p = self.resolve(path)
            if not p.exists():
                # Try searching recursively
                matches = list(Path(os.getcwd()).rglob(Path(path).name))
                if matches:
                    p = matches[0]
                else:
                    return {"ok": False, "error": f"File not found: {path}"}
            if p.is_dir():
                return {"ok": False, "error": f"{path} is a directory. Use /ls instead."}
            content = p.read_text(encoding="utf-8", errors="replace")
            lines = content.count("\n") + 1
            return {
                "ok": True, "path": str(p), "name": p.name,
                "language": self.CODE_EXTS.get(p.suffix.lower(), "Unknown"),
                "lines": lines, "size_kb": round(p.stat().st_size/1024, 2),
                "content": content[:10000], "truncated": len(content) > 10000,
                "full_content": content
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── EDIT FILE — find & replace ──
    def edit_file_replace(self, path: str, old_text: str, new_text: str) -> Dict:
        """Find exact string in file and replace it."""
        try:
            r = self.read_file(path)
            if not r["ok"]: return r
            content = r["full_content"]
            if old_text not in content:
                return {"ok": False, "error": f"Text not found in {path}:\n'{old_text[:80]}'"}
            count = content.count(old_text)
            new_content = content.replace(old_text, new_text, 1)
            p = self.resolve(path)
            p.write_text(new_content, encoding="utf-8")
            return {"ok": True, "path": str(p),
                    "msg": f"✅ Replaced 1 occurrence (found {count} total). File saved."}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── EDIT FILE — replace entire content ──
    def overwrite_file(self, path: str, new_content: str) -> Dict:
        return self.create_file(path, new_content, overwrite=True)

    # ── APPEND TO FILE ──
    def append_file(self, path: str, content: str) -> Dict:
        try:
            p = self.resolve(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(content)
            return {"ok": True, "path": str(p), "msg": f"✅ Appended {len(content)} chars to {p.name}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── INSERT LINE ──
    def insert_line(self, path: str, line_number: int, text: str) -> Dict:
        """Insert text after given line number (1-indexed)."""
        try:
            r = self.read_file(path)
            if not r["ok"]: return r
            lines = r["full_content"].splitlines(keepends=True)
            idx = min(line_number, len(lines))
            lines.insert(idx, text + "\n")
            p = self.resolve(path)
            p.write_text("".join(lines), encoding="utf-8")
            return {"ok": True, "path": str(p),
                    "msg": f"✅ Inserted line after line {line_number}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── DELETE FILE ──
    def delete_file(self, path: str) -> Dict:
        try:
            p = self.resolve(path)
            if not p.exists():
                return {"ok": False, "error": f"Not found: {p}"}
            if p.is_dir():
                return {"ok": False, "error": f"{p} is a directory. Use delete_folder."}
            p.unlink()
            return {"ok": True, "msg": f"✅ Deleted file: {p}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── DELETE FOLDER ──
    def delete_folder(self, path: str, force: bool = False) -> Dict:
        try:
            p = self.resolve(path)
            if not p.exists():
                return {"ok": False, "error": f"Folder not found: {p}"}
            if not p.is_dir():
                return {"ok": False, "error": f"{p} is a file. Use delete_file."}
            if force:
                shutil.rmtree(p)
                return {"ok": True, "msg": f"✅ Deleted folder (with contents): {p}"}
            else:
                p.rmdir()  # Only works if empty
                return {"ok": True, "msg": f"✅ Deleted empty folder: {p}"}
        except OSError as e:
            return {"ok": False, "error": f"Folder not empty. Use /rmdir -f to force. ({e})"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── RENAME / MOVE ──
    def rename(self, src: str, dst: str) -> Dict:
        try:
            s = self.resolve(src)
            d = self.resolve(dst)
            if not s.exists():
                return {"ok": False, "error": f"Source not found: {s}"}
            d.parent.mkdir(parents=True, exist_ok=True)
            s.rename(d)
            return {"ok": True, "msg": f"✅ Renamed: {s.name} → {d.name}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── COPY ──
    def copy(self, src: str, dst: str) -> Dict:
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
            return {"ok": True, "msg": f"✅ Copied: {s.name} → {d}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── LIST DIRECTORY ──
    def list_dir(self, path: str = ".", show_hidden: bool = False,
                 recursive: bool = False) -> Dict:
        try:
            p = self.resolve(path)
            if not p.exists():
                return {"ok": False, "error": f"Directory not found: {p}"}
            if not p.is_dir():
                return {"ok": False, "error": f"{p} is a file, not a directory."}

            items = []
            ignore = {".git","__pycache__","node_modules",".venv","venv","dist","build"}

            if recursive:
                for fp in sorted(p.rglob("*")):
                    if not show_hidden and fp.name.startswith("."): continue
                    if any(ign in fp.parts for ign in ignore): continue
                    items.append({
                        "name": str(fp.relative_to(p)),
                        "type": "dir" if fp.is_dir() else "file",
                        "size_kb": round(fp.stat().st_size/1024,1) if fp.is_file() else 0,
                        "ext": fp.suffix
                    })
            else:
                for fp in sorted(p.iterdir()):
                    if not show_hidden and fp.name.startswith("."): continue
                    items.append({
                        "name": fp.name,
                        "type": "dir" if fp.is_dir() else "file",
                        "size_kb": round(fp.stat().st_size/1024,1) if fp.is_file() else 0,
                        "ext": fp.suffix
                    })

            dirs  = [i for i in items if i["type"] == "dir"]
            files = [i for i in items if i["type"] == "file"]
            return {"ok": True, "path": str(p), "dirs": dirs,
                    "files": files, "total": len(items)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── SEARCH IN FILES ──
    def grep(self, pattern: str, path: str = ".", recursive: bool = True) -> List[Dict]:
        """Search for pattern in files."""
        results = []
        try:
            p = self.resolve(path)
            files = p.rglob("*") if recursive else p.iterdir()
            for fp in sorted(files):
                if fp.is_file() and fp.suffix in self.READABLE:
                    try:
                        content = fp.read_text(encoding="utf-8", errors="replace")
                        for i, line in enumerate(content.splitlines(), 1):
                            if pattern.lower() in line.lower():
                                results.append({
                                    "file": str(fp.relative_to(p)),
                                    "line": i, "text": line.strip()
                                })
                    except: continue
        except Exception: pass
        return results[:50]

    # ── CLIPBOARD ──
    def get_clipboard(self) -> Optional[str]:
        try:
            if sys.platform == "darwin":
                return subprocess.check_output(["pbpaste"]).decode("utf-8", errors="replace")
            elif sys.platform.startswith("linux"):
                for cmd in [["xclip","-selection","clipboard","-o"],
                             ["xsel","--clipboard","--output"]]:
                    try: return subprocess.check_output(cmd).decode("utf-8",errors="replace")
                    except: continue
            elif sys.platform == "win32":
                import tkinter as tk
                r = tk.Tk(); r.withdraw(); return r.clipboard_get()
        except: pass
        return None

    # ── PROJECT SCAN ──
    def scan_project(self, dirpath: str = ".", max_files: int = 80) -> Dict:
        try:
            p = self.resolve(dirpath)
            ignore = {".git","__pycache__","node_modules",".venv","venv","dist","build",".next"}
            files = []
            for fp in sorted(p.rglob("*")):
                if any(ign in fp.parts for ign in ignore): continue
                if fp.is_file() and fp.suffix.lower() in self.CODE_EXTS:
                    files.append({
                        "path": str(fp.relative_to(p)),
                        "lang": self.CODE_EXTS.get(fp.suffix.lower(),""),
                        "size_kb": round(fp.stat().st_size/1024,1)
                    })
                if len(files) >= max_files: break
            by_lang: Dict[str, list] = {}
            for f in files:
                by_lang.setdefault(f["lang"], []).append(f["path"])
            return {"ok": True, "dir": str(p), "files": files,
                    "by_lang": by_lang, "count": len(files)}
        except Exception as e:
            return {"ok": False, "error": str(e)}


# ─────────────────────────────────────────────
# DAILY LIFE AGENT
# ─────────────────────────────────────────────
class DailyAgent:
    def __init__(self):
        self.reminders: List[Dict] = []
        threading.Thread(target=self._check_reminders, daemon=True).start()

    def get_time(self) -> str:
        return datetime.now().strftime("%A, %B %d, %Y — %I:%M %p")

    def get_weather(self, city: str) -> Dict:
        try:
            url = f"https://wttr.in/{quote_plus(city)}?format=j1"
            if REQUESTS_OK:
                data = req_lib.get(url, timeout=8).json()
            else:
                with urlopen(Request(url), timeout=8) as r:
                    data = json.loads(r.read().decode())
            cur  = data["current_condition"][0]
            area = data["nearest_area"][0]
            return {
                "ok": True,
                "location": f"{area['areaName'][0]['value']}, {area['country'][0]['value']}",
                "temp_c":   cur["temp_C"], "temp_f": cur["temp_F"],
                "feels_c":  cur["FeelsLikeC"],
                "humidity": cur["humidity"],
                "desc":     cur["weatherDesc"][0]["value"],
                "wind_kmph":cur["windspeedKmph"],
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def add_reminder(self, text: str, minutes: int) -> str:
        due = datetime.now() + timedelta(minutes=minutes)
        self.reminders.append({"text": text, "due": due, "notified": False})
        return f"Reminder set: '{text}' in {minutes} min ({due.strftime('%I:%M %p')})"

    def _check_reminders(self):
        while True:
            for r in self.reminders:
                if not r["notified"] and datetime.now() >= r["due"]:
                    r["notified"] = True
                    print(f"\n{C.WARN}{C.BOLD}⏰ REMINDER: {r['text']}{C.RESET}\n")
            time.sleep(30)

    def calculate(self, expr: str) -> str:
        try:
            safe = re.sub(r"[^0-9+\-*/().%, ^sqrtabs]","", expr)
            safe = safe.replace("^","**").replace("%","/100")
            result = eval(safe, {"__builtins__":{}},
                          {"abs":abs,"round":round,"min":min,"max":max,"pow":pow})
            return f"{expr} = {result}"
        except Exception as e:
            return f"Can't calculate '{expr}': {e}"

    def convert(self, val: float, frm: str, to: str) -> str:
        table = {
            ("km","miles"):0.621371,("miles","km"):1.60934,
            ("m","ft"):3.28084,("ft","m"):0.3048,
            ("cm","in"):0.393701,("in","cm"):2.54,
            ("kg","lbs"):2.20462,("lbs","kg"):0.453592,
            ("g","oz"):0.035274,("oz","g"):28.3495,
            ("l","gal"):0.264172,("gal","l"):3.78541,
            ("ml","floz"):0.033814,("floz","ml"):29.5735,
        }
        key = (frm.lower(), to.lower())
        if key in table:
            return f"{val} {frm} = {val * table[key]:.4f} {to}"
        f2, t2 = frm.lower()[0], to.lower()[0]
        if f2=="c" and t2=="f": return f"{val}°C = {val*9/5+32:.1f}°F"
        if f2=="f" and t2=="c": return f"{val}°F = {(val-32)*5/9:.1f}°C"
        if f2=="c" and t2=="k": return f"{val}°C = {val+273.15:.2f}K"
        if f2=="k" and t2=="c": return f"{val}K = {val-273.15:.2f}°C"
        return f"Conversion {frm} → {to} not supported"

    def sysinfo(self) -> str:
        import platform
        return (f"OS: {platform.system()} {platform.release()}\n"
                f"Python: {sys.version.split()[0]}\n"
                f"Hostname: {socket.gethostname()}\n"
                f"CWD: {os.getcwd()}\n"
                f"Home: {Path.home()}")


# ─────────────────────────────────────────────
# VOICE OUT  — faster, non-blocking, +10% rate
# ─────────────────────────────────────────────
class VoiceOut:
    VOICES = {"neerja":"en-IN-NeerjaNeural", "ava":"en-IN-AvaNeural",
              "aria":"en-US-AriaNeural",     "jenny":"en-US-JennyNeural"}

    def __init__(self, voice="neerja", rate="+10%", pitch="+2Hz"):
        # Rate bumped to +10% (was -5%)
        self.voice_name = self.VOICES.get(voice, self.VOICES["neerja"])
        self.rate  = rate
        self.pitch = pitch
        self.tmp   = tempfile.mkdtemp(prefix="sylvi_tts_")
        self._lock = threading.Lock()
        self.enabled = True
        self._q: asyncio.Queue = None   # not used directly
        self.engine = "edge" if EDGE_TTS_OK else ("gtts" if GTTS_OK else None)
        if self.engine:
            print(f"{C.INFO}🔊 Voice Out : {self.engine.upper()} "
                  f"→ {self.voice_name}  rate={self.rate}{C.RESET}")
        else:
            print(f"{C.WARN}🔇 Voice Out : No TTS (text only){C.RESET}")

    def speak(self, text: str, wait: bool = False):
        if not self.enabled or not self.engine: return
        clean = re.sub(r'\033\[[0-9;]*m|[*_`~]|https?://\S+', '', text)
        clean = re.sub(r'\s+', ' ', clean).strip()
        if not clean: return
        # Split into sentences for faster first-word latency
        sentences = self._split_sentences(clean)
        t = threading.Thread(target=self._speak_all, args=(sentences,), daemon=True)
        t.start()
        if wait: t.join()

    def stop(self):
        if PYGAME_OK:
            try: pygame.mixer.music.stop()
            except: pass

    def _split_sentences(self, text: str, max_chunk: int = 180) -> List[str]:
        """Split text into natural chunks for lower latency."""
        parts = re.split(r'(?<=[.!?])\s+', text)
        chunks, cur = [], ""
        for p in parts:
            if len(cur) + len(p) < max_chunk:
                cur = (cur + " " + p).strip()
            else:
                if cur: chunks.append(cur)
                cur = p
        if cur: chunks.append(cur)
        return chunks or [text[:max_chunk]]

    def _speak_all(self, sentences: List[str]):
        for s in sentences:
            if self.engine == "edge":
                asyncio.run(self._edge_speak(s))
            elif self.engine == "gtts":
                self._gtts_speak(s)

    async def _edge_speak(self, text: str):
        try:
            fname = os.path.join(self.tmp, f"t{int(time.time()*1000)}.mp3")
            comm = edge_tts.Communicate(text=text, voice=self.voice_name,
                                         rate=self.rate, pitch=self.pitch,
                                         volume="+15%")
            await comm.save(fname)
            self._play(fname)
        except Exception:
            try:  # voice fallback
                fname2 = os.path.join(self.tmp, f"t{int(time.time()*1000)}_fb.mp3")
                await edge_tts.Communicate(text=text,voice="en-IN-NeerjaNeural").save(fname2)
                self._play(fname2)
            except: pass

    def _gtts_speak(self, text: str):
        try:
            fname = os.path.join(self.tmp, f"t{int(time.time()*1000)}.mp3")
            gTTS(text=text, lang='en', tld='co.in', slow=False).save(fname)
            self._play(fname)
        except: pass

    def _play(self, path: str):
        try:
            with self._lock:
                if PYGAME_OK:
                    pygame.mixer.music.load(path)
                    pygame.mixer.music.play()
                    while pygame.mixer.music.get_busy():
                        time.sleep(0.03)   # tighter poll = less lag
                elif sys.platform == "darwin":
                    subprocess.run(["afplay", path], capture_output=True)
                elif sys.platform.startswith("linux"):
                    for p in ["mpg123","mpg321"]:
                        try: subprocess.run([p,path],capture_output=True,check=True); break
                        except: continue
                elif sys.platform == "win32":
                    import winsound
                    winsound.PlaySound(path, winsound.SND_FILENAME)
        except: pass
        finally:
            try: os.remove(path)
            except: pass


# ─────────────────────────────────────────────
# VOICE IN
# ─────────────────────────────────────────────
class VoiceIn:
    def __init__(self):
        self.engine=None; self.whisper_model=None
        self.recognizer=None; self.enabled=False
        self.sample_rate=16000

        if WHISPER_OK and SD_OK:
            print(f"{C.INFO}🎤 Voice In  : Whisper (loading base)...{C.RESET}",end="",flush=True)
            try:
                self.whisper_model = openai_whisper.load_model("base")
                self.engine="whisper"; self.enabled=True
                print(" ✓")
            except Exception as e:
                print(f" ✗ ({e})")

        if not self.enabled and SR_OK:
            self.recognizer = sr.Recognizer()
            self.recognizer.dynamic_energy_threshold = True
            self.recognizer.energy_threshold = 300
            self.engine="sr"; self.enabled=True
            print(f"{C.INFO}🎤 Voice In  : SpeechRecognition (Google){C.RESET}")

        if not self.enabled:
            print(f"{C.WARN}🎤 Voice In  : Unavailable — keyboard only{C.RESET}")

    def listen(self, timeout=8, phrase_timeout=5) -> Optional[str]:
        if not self.enabled: return None
        if self.engine=="whisper": return self._whisper(timeout)
        return self._sr(timeout, phrase_timeout)

    def _whisper(self, timeout):
        try:
            print(f"\r{C.MIC}🔴 Recording {timeout}s...{C.RESET} ",end="",flush=True)
            rec = sd.rec(int(timeout*self.sample_rate),
                         samplerate=self.sample_rate, channels=1, dtype='float32')
            for i in range(timeout):
                time.sleep(1)
                print(f"\r{C.MIC}🔴 {timeout-i-1}s {C.RESET}",end="",flush=True)
            sd.wait()
            print(f"\r{C.DIM}⚙ Transcribing...{C.RESET} ",end="",flush=True)
            tmp = tempfile.mktemp(suffix=".wav")
            audio = (rec*32767).astype(np.int16)
            with wave.open(tmp,'w') as wf:
                wf.setnchannels(1); wf.setsampwidth(2)
                wf.setframerate(self.sample_rate); wf.writeframes(audio.tobytes())
            result = self.whisper_model.transcribe(tmp,language="en",fp16=False)
            os.remove(tmp)
            return result["text"].strip() or None
        except Exception as e:
            print(f"\r{C.ERR}⚠ {e}{C.RESET}"); return None

    def _sr(self, timeout, phrase_timeout):
        try:
            with sr.Microphone() as src:
                self.recognizer.adjust_for_ambient_noise(src, duration=0.4)
                print(f"\r{C.MIC}🔴 Listening...{C.RESET} ",end="",flush=True)
                audio = self.recognizer.listen(src,timeout=timeout,phrase_time_limit=phrase_timeout)
            text = self.recognizer.recognize_google(audio, language="en-IN")
            return text.strip() or None
        except sr.WaitTimeoutError: print(f"\r{C.DIM}(no speech){C.RESET} "); return None
        except sr.UnknownValueError: print(f"\r{C.DIM}(unclear){C.RESET} "); return None
        except Exception as e: print(f"\r{C.ERR}⚠ {e}{C.RESET}"); return None


# ─────────────────────────────────────────────
# MULTI-AGENT BRAIN
# ─────────────────────────────────────────────
class SylviBrain:
    def __init__(self, api_key: str):
        base = dict(groq_api_key=api_key, model_name="llama-3.3-70b-versatile")
        self.llm      = ChatGroq(**base, temperature=0.75, max_tokens=350)
        self.llm_code = ChatGroq(**base, temperature=0.15, max_tokens=900)
        self.llm_web  = ChatGroq(**base, temperature=0.25, max_tokens=500)
        self.llm_life = ChatGroq(**base, temperature=0.45, max_tokens=450)
        self.llm_coach= ChatGroq(**base, temperature=0.20, max_tokens=500)
        self.history  = []

    def _invoke(self, llm, msgs: list) -> str:
        return llm.invoke(msgs).content

    def chat(self, text: str) -> str:
        msgs = [SystemMessage(content=MAIN_SYSTEM)] + self.history[-14:]
        msgs.append(HumanMessage(content=text))
        reply = self._invoke(self.llm, msgs)
        self.history += [HumanMessage(content=text), AIMessage(content=reply)]
        return reply

    def analyze_code(self, code: str, filename: str = "", question: str = "") -> str:
        prompt = f"File: {filename}\n\n```\n{code[:7000]}\n```"
        if question: prompt += f"\n\nUser question: {question}"
        return self._invoke(self.llm_code, [SystemMessage(content=CODE_SYSTEM),
                                             HumanMessage(content=prompt)])

    def summarize_web(self, url: str, content: str, query: str = "") -> str:
        prompt = f"URL: {url}\nQuery: {query}\n\nContent:\n{content[:5000]}"
        return self._invoke(self.llm_web, [SystemMessage(content=WEB_SYSTEM),
                                            HumanMessage(content=prompt)])

    def summarize_search(self, query: str, results: List[Dict]) -> str:
        context = "\n\n".join([
            f"**{r['title']}**\n{r['snippet']}\n{r['url']}"
            for r in results[:5] if r.get("title")
        ])
        prompt = f"User searched for: {query}\n\nSearch results:\n{context}"
        return self._invoke(self.llm_web, [SystemMessage(content=WEB_SYSTEM),
                                            HumanMessage(content=prompt)])

    def answer_daily(self, query: str, context: str = "") -> str:
        prompt = f"Context:\n{context}\n\nQuery: {query}" if context else query
        return self._invoke(self.llm_life, [SystemMessage(content=DAILY_SYSTEM),
                                             HumanMessage(content=prompt)])

    def analyze_file(self, fdata: dict, question: str = "") -> str:
        prompt = (f"File: {fdata['name']}  ({fdata.get('lines',0)} lines, "
                  f"{fdata.get('language','unknown')})\n\n{fdata.get('content','')[:8000]}")
        if question: prompt += f"\n\nQuestion: {question}"
        if fdata.get("truncated"): prompt += "\n[File truncated]"
        return self._invoke(self.llm_code, [SystemMessage(content=FILE_SYSTEM),
                                             HumanMessage(content=prompt)])

    def generate_file_content(self, description: str) -> str:
        """Generate content for a new file based on description."""
        return self._invoke(self.llm_code, [
            SystemMessage(content="Generate high-quality file content. Return ONLY the file content, no explanation."),
            HumanMessage(content=description)
        ])

    def coach_feedback(self, text: str) -> str:
        return self._invoke(self.llm_coach, [SystemMessage(content=COACH_SYSTEM),
                                              HumanMessage(content=f'Analyze:\n\n"{text}"')])

    def smart_route(self, text: str) -> str:
        t = text.lower()
        if any(w in t for w in ["search","look up","find info","browse","http","www.","news about"]):
            return "web"
        if any(w in t for w in ["weather","temperature in","how hot","how cold","raining"]):
            return "daily_weather"
        if any(w in t for w in ["what time","what day","what date","current time","today's date"]):
            return "daily_time"
        if any(w in t for w in ["calculate","compute","how much is","what is","convert",
                                  "how many","math"]) and \
           re.search(r'\d', t):
            return "daily_calc"
        if any(w in t for w in ["read file","open file","check file","show file","what's in"]) or \
           re.search(r'\b\w+\.(py|js|ts|txt|md|json|yaml|html|css|csv|log|sh)\b', t):
            return "file"
        if any(w in t for w in ["create file","make file","new file","write file",
                                  "create folder","make folder","mkdir","create a script"]):
            return "file_create"
        if any(w in t for w in ["edit file","fix file","update file","change file","modify"]):
            return "file_edit"
        return "chat"

    def generate_topic(self) -> str:
        return self._invoke(self.llm, [
            SystemMessage(content="Generate conversation practice scenarios."),
            HumanMessage(content="One engaging English practice topic with 5 vocab words and starter line.")
        ])

    def daily_challenge(self) -> str:
        return self._invoke(self.llm, [
            SystemMessage(content="You are a communication coach."),
            HumanMessage(content="Create a specific daily communication challenge with task, benefit, how-to.")
        ])

    def session_summary(self, stats: dict) -> str:
        return self._invoke(self.llm_coach, [
            SystemMessage(content="Write warm personalized coaching session summaries."),
            HumanMessage(content=f"Summarize session: {json.dumps(stats)}")
        ])

    def roleplay_start(self, scenario: str) -> str:
        return self._invoke(self.llm, [
            SystemMessage(content=ROLEPLAY_SYSTEM + f"\nScenario: {scenario}"),
            HumanMessage(content="Begin with an opening line.")
        ])

    def roleplay_continue(self, scenario: str, text: str, history: list) -> str:
        msgs = [SystemMessage(content=ROLEPLAY_SYSTEM + f"\nScenario: {scenario}")]
        msgs += history[-10:]
        msgs.append(HumanMessage(content=text))
        reply = self._invoke(self.llm, msgs)
        history += [HumanMessage(content=text), AIMessage(content=reply)]
        return reply


# ─────────────────────────────────────────────
# UI HELPERS
# ─────────────────────────────────────────────
def banner():
    print(f"""
{C.SYLVI}{C.BOLD}
 ███████╗ ██╗   ██╗██╗     ██╗   ██╗██╗
  ██╔════╝╚██╗ ██╔╝██║     ██║   ██║██║
  ███████╗ ╚████╔╝ ██║     ██║   ██║██║
  ╚════██║  ╚██╔╝  ██║     ╚██╗ ██╔╝██║
  ███████║   ██║   ███████╗ ╚████╔╝ ██║
  ╚══════╝   ╚═╝   ╚══════╝  ╚═══╝  ╚═╝{C.RESET}
{C.INFO}    🤖 Multi-Agent AI Life Assistant v3.0{C.RESET}
{C.DIM}    🌐 Search (LangChain DDG)  |  💻 Code  |  🗂️ Files  |  📅 Daily{C.RESET}
""")

def show_help():
    print(f"""
{C.BOLD}{C.HDR}╔═══════════════════ SYLVI v3 COMMANDS ═════════════════╗{C.RESET}

{C.WEB}🌐 WEB SEARCH{C.RESET}
  /search <query>         Search web (LangChain DDG + fallbacks)
  /browse <url>           Fetch & summarize any URL
  /news <topic>           Latest news on a topic

{C.CODE}💻 CODE AGENT{C.RESET}
  /code <file>            Review a code file
  /fix <file>             Find & suggest bug fixes
  /explain <file>         Explain what code does
  /project [dir]          Scan project structure
  /clipboard              Analyze code from clipboard
  /grep <pattern> [dir]   Search for pattern in files

{C.FILE}🗂️  FILE MANAGER  (NEW!){C.RESET}
  /touch <file>           Create empty file
  /newfile <file>         Create file (AI writes content if you describe it)
  /mkdir <dir>            Create directory / nested path
  /read <file>            Read & summarize file
  /ls [dir]               List directory  (add -r for recursive)
  /cat <file>             Print raw file content
  /edit <file>            Edit: find & replace text in file
  /append <file>          Append text to a file
  /delete <file>          Delete a file
  /rmdir <dir>            Delete folder  (add -f to force)
  /rename <old> <new>     Rename or move file/folder
  /copy <src> <dst>       Copy file or folder
  /grep <pattern> [dir]   Search text across files

{C.LIFE}📅 DAILY LIFE{C.RESET}
  /weather <city>         Current weather (free, no key)
  /time                   Current date & time
  /remind <n> <text>      Set reminder in n minutes
  /calc <expr>            Calculator  (e.g. 15% of 4500)
  /convert <v> <f> <t>    Unit conversion
  /sysinfo                System information

{C.SYLVI}🎙️ VOICE & CONVERSATION{C.RESET}
  /feedback               Coach analyzes your last message
  /vocab <word>           Deep-learn a word
  /topic                  Get a practice topic
  /challenge              Daily challenge
  /roleplay               Start roleplay practice
  /voice                  Toggle Sylvi's voice
  /mic                    Toggle mic input
  /speed fast|normal|slow Adjust speech speed
  /setvoice neerja|ava|aria|jenny  Change voice

{C.INFO}📊 SESSION{C.RESET}
  /stats  /summary  /save  /help  /quit

{C.DIM}💡 Just type naturally! "search Python tips", "weather in Delhi",
   "read main.py", "create folder myproject" — auto-routed!{C.RESET}
""")

def say_sylvi(text: str, agent: str = "Sylvi"):
    colors = {"Sylvi":C.SYLVI,"Web":C.WEB,"Code":C.CODE,"Daily":C.LIFE,
              "File":C.FILE,"Coach":C.COACH}
    icons  = {"Sylvi":"💜","Web":"🌐","Code":"💻","Daily":"📅",
              "File":"🗂️","Coach":"📝"}
    color = colors.get(agent, C.SYLVI)
    icon  = icons.get(agent, "💜")
    print(f"\n{color}{C.BOLD} {icon} {agent} ›{C.RESET} {color}", end="", flush=True)
    for ch in text:
        print(ch, end="", flush=True)
        time.sleep(0.008)
    print(C.RESET + "\n")

def box(text: str, title: str = "", color: str = C.COACH, width: int = 62):
    t = f" {title} " if title else ""
    pad = max(0, width - len(t))
    top = f"╔{'═'*(pad//2)}{t}{'═'*(pad-pad//2)}╗"
    print(f"\n{color}{top}{C.RESET}")
    for line in text.split('\n'):
        while len(line) > width - 2:
            print(f"{color}║ {line[:width-2]:<{width-2}}║{C.RESET}")
            line = "  " + line[width-2:]
        print(f"{color}║ {line:<{width-2}}║{C.RESET}")
    print(f"{color}╚{'═'*width}╝{C.RESET}\n")

def spin(msg, ev):
    ch = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"; i = 0
    while not ev.is_set():
        print(f"\r{C.DIM}{ch[i%len(ch)]} {msg}...{C.RESET}", end="", flush=True)
        time.sleep(0.08); i += 1
    print(f"\r{' '*60}\r", end="", flush=True)

def thinking(msg="Thinking") -> threading.Event:
    ev = threading.Event()
    threading.Thread(target=spin, args=(msg, ev), daemon=True).start()
    return ev

def status_bar(voice_on, mic_on, count, agent):
    v = f"{C.CODE}🔊{C.RESET}" if voice_on else f"{C.DIM}🔇{C.RESET}"
    m = f"{C.MIC}🎤{C.RESET}" if mic_on  else f"{C.DIM}🎤{C.RESET}"
    ac = {
        "chat":C.SYLVI,"web":C.WEB,"code":C.CODE,
        "daily":C.LIFE,"file":C.FILE
    }.get(agent, C.SYLVI)
    print(f"{C.DIM}─── {ac}{agent.upper()}{C.RESET} "
          f"{C.DIM}│{C.RESET}{v}{C.DIM}│{C.RESET}{m} "
          f"{C.DIM}│ msg #{count} ───{C.RESET}")

def result_ok(r: Dict, voice_out, label="Done") -> bool:
    """Print result dict, return ok status."""
    if r["ok"]:
        say_sylvi(r.get("msg", label))
        return True
    else:
        say_sylvi(f"Error: {r.get('error','unknown')}")
        return False


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
def main():
    banner()

    groq_key = os.environ.get("GROQ_API_KEY","").strip()
    if not groq_key:
        print(f"{C.WARN}GROQ_API_KEY not found in .env{C.RESET}")
        groq_key = input(f"{C.INFO}Enter Groq API Key: {C.RESET}").strip()
        if not groq_key:
            print(f"{C.ERR}❌ Key required. Get free at console.groq.com{C.RESET}"); sys.exit(1)
    else:
        print(f"{C.CODE}✓ API key loaded from .env{C.RESET}")

    print(f"\n{C.DIM}Initializing...{C.RESET}\n")

    voice_out = VoiceOut(rate="+10%")   # ← faster speech
    voice_in  = VoiceIn()
    search    = SearchEngine()
    fm        = FileManager()
    daily     = DailyAgent()

    try:
        brain = SylviBrain(api_key=groq_key)
        print(f"{C.INFO}🧠 AI Brain  : Groq llama-3.3-70b-versatile{C.RESET}")
        print(f"{C.FILE}🗂️  File Mgr  : create/read/edit/delete/list{C.RESET}")
        print(f"{C.LIFE}📅 Daily     : weather/reminders/calc/convert{C.RESET}")
    except Exception as e:
        print(f"{C.ERR}❌ Groq connection failed: {e}{C.RESET}"); sys.exit(1)

    # Session state
    session_start    = datetime.now()
    exchange_count   = 0; feedback_count = 0
    vocab_learned    = []; session_log = []
    last_user_text   = ""
    mic_mode         = voice_in.enabled
    roleplay_active  = False
    roleplay_scenario= ""; roleplay_history = []
    active_agent     = "chat"

    print(f"\n{C.CODE}{'─'*58}{C.RESET}")
    print(f"{C.CODE}✓ All systems ready!  Type /help for commands.{C.RESET}")
    print(f"{C.CODE}{'─'*58}{C.RESET}")
    show_help()

    # Welcome (non-blocking speak)
    ev = thinking("Waking up")
    welcome = brain.chat(
        "Introduce yourself as Sylvi v3 — a multi-agent AI with web search, "
        "file management (create/read/edit), code review, daily life help, and English coaching. "
        "Ask what they need. Be brief, warm, max 3 sentences."
    )
    ev.set(); time.sleep(0.05)
    say_sylvi(welcome)
    voice_out.speak(welcome)   # non-blocking by default → no delay after text!

    # ─────────── MAIN LOOP ───────────
    while True:
        try:
            status_bar(
                voice_out.enabled and bool(voice_out.engine),
                mic_mode and voice_in.enabled,
                exchange_count, active_agent
            )

            # ── Input ──
            if mic_mode and voice_in.enabled:
                print(f"{C.USER}{C.BOLD} You › {C.RESET}{C.DIM}[Enter=speak, type=text]{C.RESET}")
                raw = input(f"{C.USER} {C.RESET}").strip()
                if raw == "":
                    spoken = voice_in.listen()
                    if spoken:
                        print(f"{C.USER}{C.BOLD} You ›{C.RESET} {C.WEB}🎤 \"{spoken}\"{C.RESET}")
                        user_input = spoken
                    else:
                        print(f"{C.DIM}(no speech — try again or type){C.RESET}\n"); continue
                else:
                    user_input = raw
            else:
                user_input = input(f"{C.USER}{C.BOLD} You › {C.RESET}").strip()

            if not user_input: continue
            cmd = user_input.lower().strip()
            last_user_text = user_input

            # ════════════════════════════════
            # COMMANDS
            # ════════════════════════════════

            # ── Quit ──
            if cmd in ["/quit","/exit","/bye","quit","exit"]:
                voice_out.stop()
                mins = int((datetime.now()-session_start).total_seconds()/60)
                ev = thinking("Preparing summary")
                summ = brain.session_summary({
                    "duration": f"{mins} min", "exchanges": exchange_count,
                    "feedback": feedback_count, "vocab": ", ".join(vocab_learned) or "none",
                    "mode": "Voice+Text" if voice_in.enabled else "Text"
                })
                ev.set(); time.sleep(0.05)
                box(summ, "📊 Session Summary", C.COACH)
                bye = "Great session! Keep practicing every day. Goodbye! 👋"
                say_sylvi(bye); voice_out.speak(bye, wait=True)
                fname = f"sylvi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                with open(fname,"w") as f: json.dump(session_log, f, indent=2)
                print(f"{C.DIM}Saved → {fname}{C.RESET}\n"); break

            elif cmd == "/help":
                show_help()

            # ─── WEB ───
            elif cmd.startswith("/search "):
                query = user_input[8:].strip()
                ev = thinking(f"🌐 Searching: {query}")
                results = search.search(query)
                ev.set(); time.sleep(0.05)
                print(f"\n{C.WEB}{'─'*56}{C.RESET}")
                print(f"{C.WEB}🌐 Results for: {query}{C.RESET}")
                for i, r in enumerate(results[:5], 1):
                    print(f"{C.WEB} {i}. {r['title'][:58]}{C.RESET}")
                    if r.get("url"):    print(f"{C.DIM}    {r['url'][:72]}{C.RESET}")
                    if r.get("snippet"): print(f"{C.DIM}    {r['snippet'][:90]}{C.RESET}")
                print(f"{C.WEB}{'─'*56}{C.RESET}")
                # AI summary of results
                ev2 = thinking("Summarizing")
                summary = brain.summarize_search(query, results)
                ev2.set(); time.sleep(0.05)
                say_sylvi(summary, "Web"); voice_out.speak(summary)
                active_agent = "web"
                session_log.append({"type":"search","query":query,"results":len(results)})

            elif cmd.startswith("/browse "):
                url = user_input[8:].strip()
                if not url.startswith("http"): url = "https://" + url
                ev = thinking(f"Fetching {url}")
                page = search.fetch_url(url)
                ev.set(); time.sleep(0.05)
                if page["ok"]:
                    ev2 = thinking("Summarizing page")
                    summary = brain.summarize_web(url, page["text"])
                    ev2.set(); time.sleep(0.05)
                    say_sylvi(summary, "Web"); voice_out.speak(summary)
                    active_agent = "web"
                else:
                    say_sylvi(f"Couldn't fetch: {page.get('error')}")

            elif cmd.startswith("/news "):
                topic = user_input[6:].strip()
                ev = thinking(f"Searching news: {topic}")
                results = search.search(f"{topic} latest news 2025")
                ev.set(); time.sleep(0.05)
                context = "\n".join([f"• {r['title']}: {r['snippet']}" for r in results[:5]])
                ev2 = thinking("Summarizing news")
                reply = brain.answer_daily(f"Summarize latest news about: {topic}", context)
                ev2.set(); time.sleep(0.05)
                say_sylvi(reply, "Web"); voice_out.speak(reply)

            # ─── CODE ───
            elif cmd.startswith(("/code ","/fix ","/explain ")):
                parts = user_input.split(None, 1)
                action, filepath = parts[0][1:], (parts[1].strip() if len(parts)>1 else "")
                if not filepath: say_sylvi(f"Usage: /{action} <filepath>"); continue
                ev = thinking(f"Reading {filepath}")
                fdata = fm.read_file(filepath)
                ev.set(); time.sleep(0.05)
                if not fdata["ok"]: say_sylvi(f"Can't read: {fdata['error']}"); continue
                q = {"fix":"Find bugs and suggest fixes.",
                     "explain":"Explain in plain English what this code does.",
                     "code":"Full code review with improvements."}[action]
                print(f"\n{C.CODE}📄 {fdata['name']} | {fdata['language']} | {fdata['lines']} lines{C.RESET}")
                ev2 = thinking("Analyzing code")
                analysis = brain.analyze_code(fdata["content"], fdata["name"], q)
                ev2.set(); time.sleep(0.05)
                box(analysis, f"💻 {fdata['name']}", C.CODE)
                voice_out.speak(f"Analysis for {fdata['name']}: " + analysis[:200])
                active_agent = "code"
                session_log.append({"type":"code","file":filepath})

            elif cmd.startswith("/project"):
                parts = user_input.split(None, 1)
                dirpath = parts[1].strip() if len(parts)>1 else "."
                ev = thinking("Scanning project")
                pdata = fm.scan_project(dirpath)
                ev.set(); time.sleep(0.05)
                if pdata["ok"]:
                    print(f"\n{C.CODE}📁 {pdata['dir']}  ({pdata['count']} files){C.RESET}")
                    for lang, files in sorted(pdata["by_lang"].items()):
                        print(f"{C.CODE}  [{lang}]{C.RESET} "
                              + ", ".join(files[:4])
                              + (f" +{len(files)-4} more" if len(files)>4 else ""))
                    struct = "\n".join([f"- {l}: {len(f)} files"
                                        for l,f in pdata["by_lang"].items()])
                    ev2 = thinking("Analyzing structure")
                    reply = brain.answer_daily(
                        f"Describe this project structure and likely project type:\n{struct}")
                    ev2.set(); time.sleep(0.05)
                    say_sylvi(reply, "Code"); voice_out.speak(reply)
                else:
                    say_sylvi(f"Error: {pdata['error']}")

            elif cmd == "/clipboard":
                code = fm.get_clipboard()
                if not code or not code.strip():
                    say_sylvi("Clipboard empty. Copy some code first!"); continue
                print(f"\n{C.CODE}📋 Clipboard ({len(code)} chars):{C.RESET}")
                print(f"{C.DIM}{code[:200]}{'...' if len(code)>200 else ''}{C.RESET}")
                ev = thinking("Analyzing clipboard code")
                analysis = brain.analyze_code(code, "clipboard")
                ev.set(); time.sleep(0.05)
                box(analysis, "💻 Clipboard Analysis", C.CODE)
                voice_out.speak(analysis[:250])
                active_agent = "code"

            # ─── FILE MANAGER ───

            elif cmd.startswith("/touch "):
                path = user_input[7:].strip()
                r = fm.create_file(path, "")
                result_ok(r, voice_out); active_agent="file"

            elif cmd.startswith("/newfile "):
                path = user_input[9:].strip()
                print(f"{C.FILE}📄 Creating: {path}{C.RESET}")
                desc = input(f"{C.DIM}  Describe content (or press Enter for empty): {C.RESET}").strip()
                content = ""
                if desc:
                    ev = thinking("AI generating content")
                    content = brain.generate_file_content(
                        f"Generate content for a file named '{path}'. Description: {desc}")
                    ev.set(); time.sleep(0.05)
                    print(f"{C.DIM}{content[:200]}{'...' if len(content)>200 else ''}{C.RESET}")
                r = fm.create_file(path, content)
                result_ok(r, voice_out); active_agent="file"
                if r["ok"]: session_log.append({"type":"create_file","path":path})

            elif cmd.startswith("/mkdir "):
                path = user_input[7:].strip()
                r = fm.create_folder(path)
                result_ok(r, voice_out); active_agent="file"

            elif cmd.startswith("/read "):
                path = user_input[6:].strip()
                question = ""
                if " -q " in path:
                    parts = path.split(" -q ", 1)
                    path, question = parts[0].strip(), parts[1].strip()
                ev = thinking(f"Reading {path}")
                fdata = fm.read_file(path)
                ev.set(); time.sleep(0.05)
                if not fdata["ok"]: say_sylvi(f"Error: {fdata['error']}"); continue
                print(f"\n{C.FILE}📄 {fdata['name']} | {fdata['language']} | "
                      f"{fdata['lines']} lines | {fdata['size_kb']}KB{C.RESET}")
                ev2 = thinking("Analyzing")
                analysis = brain.analyze_file(fdata, question)
                ev2.set(); time.sleep(0.05)
                say_sylvi(analysis, "File"); voice_out.speak(analysis[:300])
                active_agent = "file"

            elif cmd.startswith("/cat "):
                path = user_input[5:].strip()
                fdata = fm.read_file(path)
                if not fdata["ok"]: say_sylvi(f"Error: {fdata['error']}"); continue
                print(f"\n{C.FILE}─── {fdata['name']} ───{C.RESET}")
                print(fdata["content"])
                print(f"{C.FILE}─── end ───{C.RESET}\n")

            elif cmd.startswith("/ls"):
                parts = user_input.split()
                recursive = "-r" in parts
                path = "."
                for p in parts[1:]:
                    if not p.startswith("-"): path = p; break
                result = fm.list_dir(path, recursive=recursive)
                if not result["ok"]: say_sylvi(f"Error: {result['error']}"); continue
                print(f"\n{C.FILE}📁 {result['path']}  "
                      f"({result['total']} items){C.RESET}")
                for d in result["dirs"]:
                    print(f"  {C.WARN}📁 {d['name']}/{C.RESET}")
                for f in result["files"]:
                    lang = fm.CODE_EXTS.get(f["ext"],"")
                    print(f"  {C.FILE}📄 {f['name']:<35}{C.DIM} {f['size_kb']}KB{C.RESET}"
                          + (f"  {C.DIM}[{lang}]{C.RESET}" if lang else ""))
                print()

            elif cmd.startswith("/edit "):
                path = user_input[6:].strip()
                fdata = fm.read_file(path)
                if not fdata["ok"]: say_sylvi(f"Error: {fdata['error']}"); continue
                print(f"\n{C.FILE}✏️  Editing: {fdata['name']}  ({fdata['lines']} lines){C.RESET}")
                print(f"{C.DIM}Options:{C.RESET}")
                print(f"  {C.INFO}1{C.RESET} Find & replace text")
                print(f"  {C.INFO}2{C.RESET} Append text at end")
                print(f"  {C.INFO}3{C.RESET} AI-assisted rewrite section")
                choice = input(f"  Choice [1/2/3]: ").strip()

                if choice == "1":
                    print(f"{C.DIM}Enter the exact text to find (multi-line OK, end with <<<END on own line):{C.RESET}")
                    lines = []
                    while True:
                        line = input()
                        if line == "<<<END": break
                        lines.append(line)
                    old_text = "\n".join(lines)
                    print(f"{C.DIM}Enter replacement text (end with <<<END):{C.RESET}")
                    lines2 = []
                    while True:
                        line = input()
                        if line == "<<<END": break
                        lines2.append(line)
                    new_text = "\n".join(lines2)
                    r = fm.edit_file_replace(path, old_text, new_text)
                    result_ok(r, voice_out)

                elif choice == "2":
                    print(f"{C.DIM}Text to append (end with <<<END):{C.RESET}")
                    lines = []
                    while True:
                        line = input()
                        if line == "<<<END": break
                        lines.append(line)
                    r = fm.append_file(path, "\n" + "\n".join(lines))
                    result_ok(r, voice_out)

                elif choice == "3":
                    instruction = input(f"{C.DIM}Describe what to change: {C.RESET}").strip()
                    ev = thinking("AI rewriting")
                    new_content = brain.generate_file_content(
                        f"Here is the file '{fdata['name']}':\n\n{fdata['content']}\n\n"
                        f"Instruction: {instruction}\n\n"
                        f"Return the COMPLETE updated file content only."
                    )
                    ev.set(); time.sleep(0.05)
                    r = fm.overwrite_file(path, new_content)
                    result_ok(r, voice_out)
                active_agent = "file"

            elif cmd.startswith("/append "):
                path = user_input[8:].strip()
                text = input(f"{C.DIM}Text to append: {C.RESET}")
                r = fm.append_file(path, "\n" + text)
                result_ok(r, voice_out); active_agent = "file"

            elif cmd.startswith("/delete "):
                path = user_input[8:].strip()
                confirm = input(f"{C.WARN}⚠ Delete '{path}'? [y/N]: {C.RESET}").strip().lower()
                if confirm == "y":
                    r = fm.delete_file(path)
                    result_ok(r, voice_out)
                else:
                    say_sylvi("Deletion cancelled.")

            elif cmd.startswith("/rmdir "):
                parts = user_input.split()
                force = "-f" in parts
                path = [p for p in parts[1:] if not p.startswith("-")][0] if len(parts)>1 else ""
                if not path: say_sylvi("Usage: /rmdir <dir> [-f]"); continue
                warning = f"⚠ Delete folder '{path}'"
                if force: warning += " AND ALL CONTENTS"
                confirm = input(f"{C.WARN}{warning}? [y/N]: {C.RESET}").strip().lower()
                if confirm == "y":
                    r = fm.delete_folder(path, force=force)
                    result_ok(r, voice_out)
                else:
                    say_sylvi("Deletion cancelled.")

            elif cmd.startswith("/rename "):
                parts = user_input.split(None, 3)
                if len(parts) < 3: say_sylvi("Usage: /rename <old> <new>"); continue
                r = fm.rename(parts[1], parts[2])
                result_ok(r, voice_out); active_agent = "file"

            elif cmd.startswith("/copy "):
                parts = user_input.split(None, 3)
                if len(parts) < 3: say_sylvi("Usage: /copy <src> <dst>"); continue
                r = fm.copy(parts[1], parts[2])
                result_ok(r, voice_out); active_agent = "file"

            elif cmd.startswith("/grep "):
                parts = user_input.split(None, 3)
                pattern = parts[1] if len(parts) > 1 else ""
                dirpath = parts[2] if len(parts) > 2 else "."
                if not pattern: say_sylvi("Usage: /grep <pattern> [dir]"); continue
                ev = thinking(f"Searching for '{pattern}'")
                hits = fm.grep(pattern, dirpath)
                ev.set(); time.sleep(0.05)
                if hits:
                    print(f"\n{C.FILE}🔍 Found {len(hits)} match(es) for '{pattern}':{C.RESET}")
                    for h in hits[:20]:
                        print(f"  {C.CODE}{h['file']}:{h['line']}{C.RESET}  {C.DIM}{h['text'][:80]}{C.RESET}")
                    print()
                    say_sylvi(f"Found {len(hits)} match{'es' if len(hits)>1 else ''} for '{pattern}'.", "File")
                else:
                    say_sylvi(f"No matches found for '{pattern}'.", "File")

            # ─── DAILY LIFE ───
            elif cmd.startswith("/weather"):
                parts = user_input.split(None, 1)
                city = parts[1].strip() if len(parts)>1 else "London"
                ev = thinking(f"Weather: {city}")
                w = daily.get_weather(city)
                ev.set(); time.sleep(0.05)
                if w["ok"]:
                    wtext = (f"📍 {w['location']}\n"
                             f"🌡️  {w['temp_c']}°C / {w['temp_f']}°F  feels {w['feels_c']}°C\n"
                             f"☁️  {w['desc']}\n"
                             f"💧 Humidity {w['humidity']}%  🌬️ Wind {w['wind_kmph']} km/h")
                    box(wtext, f"🌤️ Weather: {city}", C.LIFE)
                    voice_out.speak(f"In {w['location']}: {w['desc']}, {w['temp_c']} degrees.")
                    active_agent = "daily"
                else:
                    say_sylvi(f"Weather unavailable: {w.get('error')}")

            elif cmd == "/time":
                t = daily.get_time()
                say_sylvi(f"🕐 {t}", "Daily"); voice_out.speak(t)

            elif cmd.startswith("/remind "):
                parts = user_input[8:].strip().split(None, 1)
                if len(parts)<2 or not parts[0].isdigit():
                    say_sylvi("Usage: /remind <minutes> <text>"); continue
                msg = daily.add_reminder(parts[1], int(parts[0]))
                say_sylvi(msg, "Daily"); voice_out.speak(msg)

            elif cmd.startswith("/calc "):
                expr = user_input[6:].strip()
                result = daily.calculate(expr)
                say_sylvi(f"🔢 {result}", "Daily"); voice_out.speak(result)

            elif cmd.startswith("/convert "):
                parts = user_input[9:].strip().split()
                if len(parts)<3: say_sylvi("Usage: /convert <value> <from> <to>"); continue
                try:
                    result = daily.convert(float(parts[0]), parts[1], parts[2])
                    say_sylvi(f"📐 {result}", "Daily"); voice_out.speak(result)
                except ValueError:
                    say_sylvi("First argument must be a number. E.g. /convert 100 km miles")

            elif cmd == "/sysinfo":
                info = daily.sysinfo()
                box(info, "💻 System Info", C.LIFE)

            # ─── VOICE CONTROLS ───
            elif cmd == "/mic":
                if not voice_in.enabled:
                    say_sylvi("Mic unavailable. Install: pip install openai-whisper sounddevice")
                else:
                    mic_mode = not mic_mode
                    say_sylvi(f"Mic: {'ON 🎤' if mic_mode else 'OFF'}")
                    if mic_mode: voice_out.speak("Mic on! Press Enter to speak.")

            elif cmd == "/voice":
                voice_out.enabled = not voice_out.enabled
                say_sylvi(f"Voice: {'ON 🔊' if voice_out.enabled else 'OFF 🔇'}")
                if voice_out.enabled: voice_out.speak("Voice back on!")

            elif cmd.startswith("/speed "):
                sp = user_input[7:].strip().lower()
                rates = {"fast":"+30%","normal":"+10%","slow":"-10%","very slow":"-25%"}
                if sp in rates:
                    voice_out.rate = rates[sp]
                    say_sylvi(f"Speed: {sp} ({rates[sp]})")
                    voice_out.speak(f"Speed changed to {sp}.")
                else:
                    say_sylvi("Options: fast | normal | slow | very slow")

            elif cmd.startswith("/setvoice "):
                vk = user_input[10:].strip().lower()
                if vk in VoiceOut.VOICES:
                    voice_out.voice_name = VoiceOut.VOICES[vk]
                    say_sylvi(f"Voice changed to: {voice_out.voice_name}")
                    voice_out.speak("Hi! This is my new voice. How do I sound?")
                else:
                    say_sylvi(f"Options: {', '.join(VoiceOut.VOICES.keys())}")

            # ─── COACHING ───
            elif cmd == "/feedback":
                if not last_user_text: say_sylvi("Say something first!"); continue
                ev = thinking("Analyzing communication")
                fb = brain.coach_feedback(last_user_text)
                ev.set(); time.sleep(0.05)
                box(fb, "📝 Communication Coach", C.COACH)
                feedback_count += 1; voice_out.speak("Here is your feedback!")

            elif cmd.startswith("/vocab "):
                word = user_input[7:].strip()
                if not word: say_sylvi("Usage: /vocab <word>"); continue
                ev = thinking(f"Building vocab: {word}")
                reply = brain.answer_daily(
                    f"Teach '{word}': definition, pronunciation, 3 examples, synonyms, "
                    f"antonyms, memory trick. Format clearly.")
                ev.set(); time.sleep(0.05)
                box(reply, f"📖 Vocab: {word}", C.COACH)
                if word not in vocab_learned: vocab_learned.append(word)
                voice_out.speak(f"The word is: {word}. {word}.")

            elif cmd == "/topic":
                ev = thinking("Generating topic")
                topic = brain.generate_topic()
                ev.set(); time.sleep(0.05)
                box(topic, "🎯 Practice Topic", C.SYLVI)
                voice_out.speak("Here's your practice topic!")
                brain.history.append(AIMessage(content=f"[Topic: {topic[:80]}]"))

            elif cmd == "/challenge":
                ev = thinking("Creating challenge")
                ch = brain.daily_challenge()
                ev.set(); time.sleep(0.05)
                box(ch, "🏆 Daily Challenge", C.WARN)
                voice_out.speak("Here's your challenge for today!")

            elif cmd == "/roleplay":
                print(f"{C.INFO}Examples: job interview, restaurant, doctor visit, first date...{C.RESET}")
                scenario = input(f" {C.INFO}Scenario: {C.RESET}").strip()
                if not scenario: scenario = "a friendly conversation at a coffee shop"
                roleplay_scenario = scenario; roleplay_history = []
                ev = thinking("Setting up roleplay")
                opening = brain.roleplay_start(scenario)
                ev.set(); time.sleep(0.05)
                print(f"\n{C.WARN}{'═'*58}{C.RESET}")
                print(f"{C.WARN}  🎭 ROLEPLAY: {scenario}{C.RESET}")
                print(f"{C.WARN}  /stoproleplay to exit{C.RESET}")
                print(f"{C.WARN}{'═'*58}{C.RESET}")
                roleplay_active = True
                roleplay_history.append(AIMessage(content=opening))
                say_sylvi(opening); voice_out.speak(opening)

            elif cmd == "/stoproleplay":
                roleplay_active = False; roleplay_history = []
                say_sylvi("Roleplay ended! Great practice!"); active_agent = "chat"

            elif cmd == "/stats":
                mins = int((datetime.now()-session_start).total_seconds()/60)
                info = (f"⏱️  Duration  : {mins} min\n"
                        f"💬 Exchanges : {exchange_count}\n"
                        f"📝 Feedback  : {feedback_count}\n"
                        f"📖 Vocab     : {len(vocab_learned)} words\n"
                        f"🤖 Agent     : {active_agent}\n"
                        f"🎤 Input     : {'Voice+Text' if voice_in.enabled else 'Text'}\n"
                        f"🔍 Search    : Tier {search.tier} ({'LangChain' if search.tier==1 else 'DDGS' if search.tier==2 else 'HTML'})")
                box(info, "📊 Stats", C.INFO)

            elif cmd == "/summary":
                mins = int((datetime.now()-session_start).total_seconds()/60)
                ev = thinking("Writing summary")
                summ = brain.session_summary({
                    "duration":f"{mins} min","exchanges":exchange_count,
                    "feedback":feedback_count,"vocab":", ".join(vocab_learned) or "none"
                })
                ev.set(); time.sleep(0.05)
                box(summ, "📊 Summary", C.COACH)

            elif cmd == "/save":
                fname = f"sylvi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                with open(fname,"w") as f: json.dump(session_log, f, indent=2)
                say_sylvi(f"Saved → {fname}")

            # ════════════════════════════════
            # SMART CONVERSATION + AUTO-ROUTING
            # ════════════════════════════════
            else:
                exchange_count += 1
                voice_out.stop()
                route = brain.smart_route(user_input)

                # ── Auto web search ──
                if route == "web" and not roleplay_active:
                    query = re.sub(r"(search for|look up|find info about|browse|tell me about)",
                                   "", user_input, flags=re.I).strip()
                    ev = thinking(f"🌐 Searching: {query}")
                    results = search.search(query)
                    ev.set(); time.sleep(0.05)
                    ev2 = thinking("Summarizing")
                    summary = brain.summarize_search(query, results)
                    ev2.set(); time.sleep(0.05)
                    say_sylvi(summary, "Web"); voice_out.speak(summary)
                    active_agent = "web"
                    session_log.append({"type":"auto_search","q":query})
                    continue

                # ── Auto weather ──
                elif route == "daily_weather" and not roleplay_active:
                    city_m = re.search(r"weather\s+(?:in\s+|for\s+)?(.+?)(?:\?|$)", user_input, re.I)
                    city = city_m.group(1).strip() if city_m else "London"
                    ev = thinking(f"Weather: {city}")
                    w = daily.get_weather(city)
                    ev.set(); time.sleep(0.05)
                    if w["ok"]:
                        wt = (f"Weather in {w['location']}: {w['desc']}, "
                              f"{w['temp_c']}°C (feels {w['feels_c']}°C), "
                              f"humidity {w['humidity']}%, wind {w['wind_kmph']} km/h.")
                        say_sylvi(wt, "Daily"); voice_out.speak(wt)
                        active_agent = "daily"; continue
                    # fall through to chat if weather fails

                # ── Auto time ──
                elif route == "daily_time" and not roleplay_active:
                    t = daily.get_time()
                    say_sylvi(f"🕐 {t}", "Daily"); voice_out.speak(t)
                    active_agent = "daily"; continue

                # ── Auto calc ──
                elif route == "daily_calc" and not roleplay_active:
                    expr_m = re.search(r"[\d\s+\-*/().%^]+", user_input)
                    if expr_m:
                        result = daily.calculate(expr_m.group().strip())
                        say_sylvi(f"🔢 {result}", "Daily"); voice_out.speak(result)
                        active_agent = "daily"; continue

                # ── Auto file read ──
                elif route == "file" and not roleplay_active:
                    file_m = re.search(r'[\w\-./]+\.\w+', user_input)
                    if file_m:
                        path = file_m.group()
                        ev = thinking(f"Reading {path}")
                        fdata = fm.read_file(path)
                        ev.set(); time.sleep(0.05)
                        if fdata["ok"]:
                            ev2 = thinking("Analyzing")
                            analysis = brain.analyze_file(fdata, user_input)
                            ev2.set(); time.sleep(0.05)
                            say_sylvi(analysis, "File"); voice_out.speak(analysis[:300])
                            active_agent = "file"; continue

                # ── Auto file create ──
                elif route == "file_create" and not roleplay_active:
                    fname_m = re.search(r'[\w\-./]+\.\w+', user_input)
                    dirname_m = re.search(r'(?:folder|directory|dir)\s+["\']?([\w\-./]+)["\']?', user_input, re.I)
                    if fname_m:
                        path = fname_m.group()
                        ev = thinking(f"Creating {path}")
                        r = fm.create_file(path, "")
                        ev.set(); time.sleep(0.05)
                        result_ok(r, voice_out); active_agent = "file"; continue
                    elif dirname_m:
                        path = dirname_m.group(1)
                        r = fm.create_folder(path)
                        result_ok(r, voice_out); active_agent = "file"; continue

                # ── Default: chat conversation ──
                ev = thinking()
                if roleplay_active:
                    reply = brain.roleplay_continue(roleplay_scenario, user_input, roleplay_history)
                else:
                    reply = brain.chat(user_input)
                    active_agent = "chat"
                ev.set(); time.sleep(0.05)

                say_sylvi(reply)
                voice_out.speak(reply)   # ← non-blocking: text prints first, speech follows
                session_log.append({
                    "type": "roleplay" if roleplay_active else "chat",
                    "user": user_input, "sylvi": reply,
                    "ts": datetime.now().isoformat()
                })

        except KeyboardInterrupt:
            print(f"\n\n{C.WARN}Interrupted. Type /quit to end properly.{C.RESET}\n")
        except Exception as e:
            print(f"\n{C.ERR}⚠ Error: {e}{C.RESET}\n")


if __name__ == "__main__":
    main()