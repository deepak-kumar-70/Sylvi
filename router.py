"""
router.py
---------
Command dispatcher.
Parses user input, runs the correct agent action,
and returns a result dict so main.py stays thin.

Every handler returns:
  {
    "said"   : str   - text to print + speak    (empty = nothing to say)
    "box"    : str   - text for box display     (empty = no box)
    "title"  : str   - box title                (empty = no title)
    "color"  : str   - box border color
    "agent"  : str   - active agent name        (chat/web/code/daily/file)
    "stop_voice": bool - stop current TTS before replying
  }
"""

import os
import re
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from config import C, VOICES, SPEED_RATES
from brain import SylviBrain
from search_engine import SearchEngine
from file_manager import FileManager
from daily_agent import DailyAgent
from voice_out import VoiceOut
from voice_in import VoiceIn
from music_agent import MusicAgent
from system_agent import SystemAgent, APP_DB, DEV_PRESETS, VSCODE_EXTS
from vscode_agent import VSCodeAgent
import ui


# ------------------------------------------------------------------ #
#  RESULT BUILDERS                                                     #
# ------------------------------------------------------------------ #
def _r(said: str = "", box: str = "", title: str = "",
       color: str = C.SYLVI, agent: str = "chat",
       stop_voice: bool = True) -> Dict[str, Any]:
    return dict(said=said, box=box, title=title,
                color=color, agent=agent, stop_voice=stop_voice)

def _ok(r: Dict, fallback: str = "") -> str:
    return r.get("msg", fallback) if r["ok"] else f"Error: {r.get('error','')}"


# ------------------------------------------------------------------ #
#  DISPATCHER                                                          #
# ------------------------------------------------------------------ #
class Router:
    """
    Holds session state and routes every user message to the right handler.
    """

    def __init__(
        self,
        brain   : SylviBrain,
        search  : SearchEngine,
        fm      : FileManager,
        daily   : DailyAgent,
        vout    : VoiceOut,
        vin     : VoiceIn,
    ) -> None:
        self.brain  = brain
        self.search = search
        self.fm     = fm
        self.daily  = daily
        self.vout   = vout
        self.vin    = vin

        # session state
        self.session_start   = datetime.now()
        self.exchange_count  = 0
        self.feedback_count  = 0
        self.vocab_learned   : List[str] = []
        self.session_log     : List[Dict] = []
        self.last_user_text  = ""
        self.mic_mode        = vin.enabled
        self.active_agent    = "chat"
        self.roleplay_active = False
        self.roleplay_scenario = ""
        self.roleplay_history  : List = []

        # v4 agents
        self.music  = MusicAgent()
        self.system = SystemAgent()
        self.vscode = VSCodeAgent()
        self.vscode.start_server(brain)   # start AI server on port 8765

    # -------------------------------------------------------------- #
    #  MAIN ENTRY                                                      #
    # -------------------------------------------------------------- #
    def dispatch(self, user_input: str) -> Dict[str, Any]:
        """Route user_input. Returns result dict."""
        self.last_user_text = user_input
        cmd = user_input.strip()
        low = cmd.lower()

        # ---- quit ------------------------------------------------ #
        if low in ("/quit", "/exit", "/bye", "quit", "exit"):
            return self._cmd_quit()

        # ---- help ------------------------------------------------- #
        if low == "/help":
            ui.show_help()
            return _r()

        # ---- web -------------------------------------------------- #
        if low.startswith("/search "):
            return self._cmd_search(cmd[8:].strip())
        if low.startswith("/browse "):
            return self._cmd_browse(cmd[8:].strip())
        if low.startswith("/news "):
            return self._cmd_news(cmd[6:].strip())

        # ---- code ------------------------------------------------- #
        if low.startswith(("/code ", "/fix ", "/explain ")):
            return self._cmd_code(cmd)
        if low.startswith("/project"):
            parts = cmd.split(None, 1)
            return self._cmd_project(parts[1].strip() if len(parts) > 1 else ".")
        if low == "/clipboard":
            return self._cmd_clipboard()

        # ---- file manager ---------------------------------------- #
        if low.startswith("/touch "):
            return self._cmd_touch(cmd[7:].strip())
        if low.startswith("/newfile "):
            return self._cmd_newfile(cmd[9:].strip())
        if low.startswith("/mkdir "):
            return self._cmd_mkdir(cmd[7:].strip())
        if low.startswith("/read "):
            return self._cmd_read(cmd[6:].strip())
        if low.startswith("/cat "):
            return self._cmd_cat(cmd[5:].strip())
        if low.startswith("/ls"):
            return self._cmd_ls(cmd)
        if low.startswith("/edit "):
            return self._cmd_edit(cmd[6:].strip())
        if low.startswith("/append "):
            return self._cmd_append(cmd[8:].strip())
        if low.startswith("/delete "):
            return self._cmd_delete(cmd[8:].strip())
        if low.startswith("/rmdir "):
            return self._cmd_rmdir(cmd[7:].strip())
        if low.startswith("/rename "):
            return self._cmd_rename(cmd[8:].strip())
        if low.startswith("/copy "):
            return self._cmd_copy(cmd[6:].strip())
        if low.startswith("/grep "):
            return self._cmd_grep(cmd[6:].strip())

        # ---- daily life ------------------------------------------ #
        if low.startswith("/weather"):
            parts = cmd.split(None, 1)
            return self._cmd_weather(parts[1].strip() if len(parts) > 1 else "London")
        if low == "/time":
            return self._cmd_time()
        if low.startswith("/remind "):
            return self._cmd_remind(cmd[8:].strip())
        if low.startswith("/calc "):
            return self._cmd_calc(cmd[6:].strip())
        if low.startswith("/convert "):
            return self._cmd_convert(cmd[9:].strip())
        if low == "/sysinfo":
            return self._cmd_sysinfo()

        # ---- voice ------------------------------------------------ #
        if low == "/mic":
            return self._cmd_mic()
        if low == "/voice":
            return self._cmd_voice()
        if low.startswith("/speed "):
            return self._cmd_speed(cmd[7:].strip())
        if low.startswith("/setvoice "):
            return self._cmd_setvoice(cmd[10:].strip())

        # ---- music ------------------------------------------------ #
        if low.startswith("/play "):
            return self._cmd_play(cmd[6:].strip())
        if low.startswith("/queue"):
            return self._cmd_queue(cmd)
        if low in ("/next", "/skip"):
            return _r(said=self.music.next_track(), agent="music")
        if low == "/pause":
            return _r(said=self.music.pause(), agent="music")
        if low in ("/resume", "/unpause"):
            return _r(said=self.music.resume(), agent="music")
        if low == "/stop":
            return _r(said=self.music.stop(), agent="music")
        if low == "/nowplaying":
            return _r(said=self.music.now_playing(), agent="music")
        if low.startswith("/volume "):
            try:
                return _r(said=self.music.set_volume(int(cmd[8:].strip())), agent="music")
            except ValueError:
                return _r(said="Usage: /volume 0-100")

        # ---- system ----------------------------------------------- #
        if low.startswith("/install "):
            return self._cmd_install(cmd[9:].strip())
        if low.startswith("/open "):
            return self._cmd_open(cmd[6:].strip())
        if low.startswith("/kill "):
            return _r(said=_ok(self.system.kill_app(cmd[6:].strip())), agent="system")
        if low.startswith("/setup "):
            return self._cmd_setup(cmd[7:].strip())
        if low.startswith("/ps"):
            query = cmd[3:].strip()
            result = self.system.list_running(query)
            print(f"\n{C.LIFE}  Processes:\n{result}\n{C.RESET}")
            return _r()
        if low.startswith("/run "):
            r = self.system.run_powershell(cmd[5:].strip())
            out = r.get("stdout","") or r.get("stderr","") or r.get("error","error")
            return _r(said=out[:400], agent="system")
        if low == "/screenshot":
            r = self.system.screenshot()
            return _r(said=_ok(r), agent="system")

        # ---- vscode ----------------------------------------------- #
        if low.startswith("/vscode"):
            return self._cmd_vscode(cmd)

        # ---- coaching -------------------------------------------- #
        if low == "/feedback":
            return self._cmd_feedback()
        if low.startswith("/vocab "):
            return self._cmd_vocab(cmd[7:].strip())
        if low == "/topic":
            return self._cmd_topic()
        if low == "/challenge":
            return self._cmd_challenge()
        if low == "/roleplay":
            return self._cmd_roleplay()
        if low == "/stoproleplay":
            return self._cmd_stoproleplay()

        # ---- session --------------------------------------------- #
        if low == "/stats":
            return self._cmd_stats()
        if low == "/summary":
            return self._cmd_summary()
        if low == "/save":
            return self._cmd_save()

        # ---- smart conversation ---------------------------------- #
        return self._smart_dispatch(user_input)

    # ============================================================== #
    #  WEB HANDLERS                                                    #
    # ============================================================== #
    def _cmd_search(self, query: str) -> Dict:
        ev = ui.thinking(f"Searching: {query}")
        results = self.search.search(query)
        ev.set()

        # print raw results
        print(f"\n{C.WEB}  Results for: {query}{C.RESET}")
        for i, r in enumerate(results[:5], 1):
            print(f"  {i}. {r['title'][:60]}")
            if r.get("url"):     print(f"     {C.DIM}{r['url'][:72]}{C.RESET}")
            if r.get("snippet"): print(f"     {C.DIM}{r['snippet'][:90]}{C.RESET}")
        print()

        ev2    = ui.thinking("Summarising results")
        summary = self.brain.summarize_search_results(query, results)
        ev2.set()

        self._log("search", query=query)
        self.active_agent = "web"
        return _r(said=summary, agent="web")

    def _cmd_browse(self, url: str) -> Dict:
        if not url.startswith("http"):
            url = "https://" + url
        ev   = ui.thinking(f"Fetching {url}")
        page = self.search.fetch_url(url)
        ev.set()
        if not page["ok"]:
            return _r(said=f"Could not fetch: {page.get('error')}", agent="web")
        ev2     = ui.thinking("Summarising page")
        summary = self.brain.summarize_web(url, page["text"])
        ev2.set()
        self.active_agent = "web"
        return _r(said=summary, agent="web")

    def _cmd_news(self, topic: str) -> Dict:
        ev      = ui.thinking(f"Searching news: {topic}")
        results = self.search.search(f"{topic} latest news 2025")
        ev.set()
        context = "\n".join(f"- {r['title']}: {r['snippet']}" for r in results[:5])
        ev2     = ui.thinking("Summarising news")
        reply   = self.brain.answer_daily(f"Summarise latest news about: {topic}", context)
        ev2.set()
        self.active_agent = "web"
        return _r(said=reply, agent="web")

    # ============================================================== #
    #  CODE HANDLERS                                                   #
    # ============================================================== #
    def _cmd_code(self, cmd: str) -> Dict:
        parts  = cmd.split(None, 1)
        action = parts[0][1:]                              # code / fix / explain
        path   = parts[1].strip() if len(parts) > 1 else ""
        if not path:
            return _r(said=f"Usage: /{action} <filepath>")

        ev    = ui.thinking(f"Reading {path}")
        fdata = self.fm.read_file(path)
        ev.set()
        if not fdata["ok"]:
            return _r(said=f"Cannot read: {fdata['error']}")

        question = {
            "fix"    : "Find bugs and suggest specific fixes.",
            "explain": "Explain what this code does in plain language.",
            "code"   : "Provide a thorough code review with improvements.",
        }.get(action, "")

        print(f"\n{C.CODE}  {fdata['name']}  |  {fdata['language']}  |  "
              f"{fdata['lines']} lines{C.RESET}")

        ev2      = ui.thinking("Analysing code")
        analysis = self.brain.analyze_code(fdata["content"], fdata["name"], question)
        ev2.set()

        self._log("code", file=path)
        self.active_agent = "code"
        return _r(box=analysis, title=f"Code: {fdata['name']}",
                  color=C.CODE, agent="code",
                  said=f"Analysis for {fdata['name']} ready.")

    def _cmd_project(self, dirpath: str) -> Dict:
        ev    = ui.thinking("Scanning project")
        pdata = self.fm.scan_project(dirpath)
        ev.set()
        if not pdata["ok"]:
            return _r(said=f"Error: {pdata['error']}")

        print(f"\n{C.CODE}  {pdata['dir']}  ({pdata['count']} files){C.RESET}")
        for lang, files in sorted(pdata["by_lang"].items()):
            preview = ", ".join(files[:4])
            more    = f" +{len(files)-4} more" if len(files) > 4 else ""
            print(f"  [{lang}]  {preview}{more}")
        print()

        struct = "\n".join(f"  {l}: {len(f)} files" for l, f in pdata["by_lang"].items())
        ev2    = ui.thinking("Analysing structure")
        reply  = self.brain.answer_daily(
            f"Describe this project structure and likely project type:\n{struct}"
        )
        ev2.set()
        self.active_agent = "code"
        return _r(said=reply, agent="code")

    def _cmd_clipboard(self) -> Dict:
        code = self.fm.get_clipboard()
        if not code or not code.strip():
            return _r(said="Clipboard is empty. Copy some code first.")
        print(f"\n{C.CODE}  Clipboard code ({len(code)} chars):{C.RESET}")
        print(f"{C.DIM}{code[:200]}{'...' if len(code) > 200 else ''}{C.RESET}")
        ev       = ui.thinking("Analysing clipboard code")
        analysis = self.brain.analyze_code(code, "clipboard")
        ev.set()
        self.active_agent = "code"
        return _r(box=analysis, title="Clipboard Code Analysis",
                  color=C.CODE, agent="code",
                  said="Clipboard code analysis ready.")

    # ============================================================== #
    #  FILE HANDLERS                                                   #
    # ============================================================== #
    def _cmd_touch(self, path: str) -> Dict:
        r = self.fm.create_file(path, "")
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_newfile(self, path: str) -> Dict:
        print(f"{C.FILE}  Creating: {path}{C.RESET}")
        desc = input(f"  Describe content (or Enter for empty): ").strip()
        content = ""
        if desc:
            ev      = ui.thinking("Generating file content")
            content = self.brain.generate_file_content(
                f"Generate content for a file named '{path}'. Description: {desc}"
            )
            ev.set()
            print(f"{C.DIM}  {content[:160]}{'...' if len(content) > 160 else ''}{C.RESET}")
        r = self.fm.create_file(path, content)
        if r["ok"]:
            self._log("create_file", path=path)
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_mkdir(self, path: str) -> Dict:
        r = self.fm.create_folder(path)
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_read(self, arg: str) -> Dict:
        # support:  /read file.py -q what does this do?
        path, question = arg, ""
        if " -q " in arg:
            path, question = arg.split(" -q ", 1)
            path, question = path.strip(), question.strip()

        ev    = ui.thinking(f"Reading {path}")
        fdata = self.fm.read_file(path)
        ev.set()
        if not fdata["ok"]:
            return _r(said=f"Error: {fdata['error']}")

        print(f"\n{C.FILE}  {fdata['name']}  |  {fdata['language']}  |  "
              f"{fdata['lines']} lines  |  {fdata['size_kb']} KB{C.RESET}")

        ev2      = ui.thinking("Analysing")
        analysis = self.brain.analyze_file(fdata, question)
        ev2.set()

        self.active_agent = "file"
        return _r(said=analysis, agent="File")

    def _cmd_cat(self, path: str) -> Dict:
        fdata = self.fm.read_file(path)
        if not fdata["ok"]:
            return _r(said=f"Error: {fdata['error']}")
        print(f"\n{C.FILE}--- {fdata['name']} ---{C.RESET}")
        print(fdata["content"])
        print(f"{C.FILE}--- end ---{C.RESET}\n")
        return _r()

    def _cmd_ls(self, cmd: str) -> Dict:
        parts     = cmd.split()
        recursive = "-r" in parts
        path      = next((p for p in parts[1:] if not p.startswith("-")), ".")
        result    = self.fm.list_dir(path, recursive=recursive)
        if not result["ok"]:
            return _r(said=f"Error: {result['error']}")

        print(f"\n{C.FILE}  {result['path']}  ({result['total']} items){C.RESET}")
        for d in result["dirs"]:
            print(f"  {C.WARN}  {d['name']}/{C.RESET}")
        for f in result["files"]:
            lang = self.fm.CODE_EXT_MAP.get(f["ext"], "")
            tag  = f"  [{lang}]" if lang else ""
            print(f"  {C.FILE}  {f['name']:<38}{C.DIM}{f['size_kb']} KB{tag}{C.RESET}")
        print()
        return _r()

    def _cmd_edit(self, path: str) -> Dict:
        fdata = self.fm.read_file(path)
        if not fdata["ok"]:
            return _r(said=f"Error: {fdata['error']}")

        print(f"\n{C.FILE}  Editing: {fdata['name']}  ({fdata['lines']} lines){C.RESET}")
        print(f"  1  Find and replace text")
        print(f"  2  Append text at end")
        print(f"  3  AI-assisted rewrite\n")
        choice = input("  Choice [1/2/3]: ").strip()

        if choice == "1":
            print("  Enter text to find (end with <<<END on its own line):")
            old = self._multiline_input()
            print("  Enter replacement (end with <<<END):")
            new = self._multiline_input()
            r   = self.fm.edit_replace(path, old, new)
            return _r(said=_ok(r), agent="file")

        if choice == "2":
            print("  Text to append (end with <<<END):")
            text = self._multiline_input()
            r    = self.fm.append_file(path, "\n" + text)
            return _r(said=_ok(r), agent="file")

        if choice == "3":
            instruction = input("  Describe what to change: ").strip()
            ev          = ui.thinking("AI rewriting")
            new_content = self.brain.generate_file_content(
                f"File '{fdata['name']}':\n\n{fdata['content']}\n\n"
                f"Instruction: {instruction}\n\n"
                "Return the complete updated file content only."
            )
            ev.set()
            r = self.fm.overwrite_file(path, new_content)
            return _r(said=_ok(r), agent="file")

        return _r(said="Edit cancelled.")

    def _cmd_append(self, path: str) -> Dict:
        text = input("  Text to append: ")
        r    = self.fm.append_file(path, "\n" + text)
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_delete(self, path: str) -> Dict:
        confirm = input(f"  Delete '{path}'? [y/N]: ").strip().lower()
        if confirm != "y":
            return _r(said="Deletion cancelled.")
        r = self.fm.delete_file(path)
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_rmdir(self, arg: str) -> Dict:
        parts = arg.split()
        force = "-f" in parts
        path  = next((p for p in parts if not p.startswith("-")), "")
        if not path:
            return _r(said="Usage: /rmdir <dir> [-f]")
        label = f"Delete folder '{path}'" + (" AND ALL CONTENTS" if force else "")
        if input(f"  {label}? [y/N]: ").strip().lower() != "y":
            return _r(said="Deletion cancelled.")
        r = self.fm.delete_folder(path, force=force)
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_rename(self, arg: str) -> Dict:
        parts = arg.split(None, 1)
        if len(parts) < 2:
            return _r(said="Usage: /rename <old> <new>")
        r = self.fm.rename(parts[0], parts[1])
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_copy(self, arg: str) -> Dict:
        parts = arg.split(None, 1)
        if len(parts) < 2:
            return _r(said="Usage: /copy <src> <dst>")
        r = self.fm.copy(parts[0], parts[1])
        self.active_agent = "file"
        return _r(said=_ok(r), agent="file")

    def _cmd_grep(self, arg: str) -> Dict:
        parts   = arg.split(None, 1)
        pattern = parts[0]
        dirpath = parts[1].strip() if len(parts) > 1 else "."
        ev      = ui.thinking(f"Searching for '{pattern}'")
        hits    = self.fm.grep(pattern, dirpath)
        ev.set()
        if hits:
            print(f"\n{C.FILE}  {len(hits)} match(es) for '{pattern}':{C.RESET}")
            for h in hits[:20]:
                print(f"  {C.CODE}{h['file']}:{h['line']}{C.RESET}"
                      f"  {C.DIM}{h['text'][:80]}{C.RESET}")
            print()
            return _r(said=f"Found {len(hits)} match(es) for '{pattern}'.", agent="File")
        return _r(said=f"No matches found for '{pattern}'.")

    # ============================================================== #
    #  DAILY LIFE HANDLERS                                             #
    # ============================================================== #
    def _cmd_weather(self, city: str) -> Dict:
        ev = ui.thinking(f"Weather: {city}")
        w  = self.daily.get_weather(city)
        ev.set()
        if not w["ok"]:
            return _r(said=f"Weather unavailable: {w.get('error')}", agent="daily")
        info = (
            f"Location  : {w['location']}\n"
            f"Temp      : {w['temp_c']} C  /  {w['temp_f']} F"
            f"  (feels {w['feels_c']} C)\n"
            f"Condition : {w['desc']}\n"
            f"Humidity  : {w['humidity']}%\n"
            f"Wind      : {w['wind_kmph']} km/h"
        )
        spoken = (f"Weather in {w['location']}: {w['desc']}, "
                  f"{w['temp_c']} degrees Celsius, feels like {w['feels_c']}.")
        self.active_agent = "daily"
        return _r(box=info, title=f"Weather: {city}", color=C.LIFE,
                  said=spoken, agent="daily")

    def _cmd_time(self) -> Dict:
        t = self.daily.get_time()
        return _r(said=t, agent="daily")

    def _cmd_remind(self, arg: str) -> Dict:
        parts = arg.split(None, 1)
        if len(parts) < 2 or not parts[0].isdigit():
            return _r(said="Usage: /remind <minutes> <reminder text>")
        msg = self.daily.add_reminder(parts[1], int(parts[0]))
        return _r(said=msg, agent="daily")

    def _cmd_calc(self, expr: str) -> Dict:
        result = self.daily.calculate(expr)
        return _r(said=result, agent="daily")

    def _cmd_convert(self, arg: str) -> Dict:
        parts = arg.split()
        if len(parts) < 3:
            return _r(said="Usage: /convert <value> <from_unit> <to_unit>")
        try:
            result = self.daily.convert(float(parts[0]), parts[1], parts[2])
            return _r(said=result, agent="daily")
        except ValueError:
            return _r(said="First argument must be a number.  e.g. /convert 100 km miles")

    def _cmd_sysinfo(self) -> Dict:
        info = self.daily.sysinfo()
        return _r(box=info, title="System Info", color=C.LIFE, agent="daily", said="")

    # ============================================================== #
    #  VOICE HANDLERS                                                  #
    # ============================================================== #
    def _cmd_mic(self) -> Dict:
        if not self.vin.enabled:
            return _r(said="Mic unavailable. "
                           "Install: pip install openai-whisper sounddevice")
        self.mic_mode = not self.mic_mode
        state = "on" if self.mic_mode else "off"
        return _r(said=f"Mic is now {state}.")

    def _cmd_voice(self) -> Dict:
        self.vout.enabled = not self.vout.enabled
        state = "on" if self.vout.enabled else "off"
        return _r(said=f"Voice is now {state}.", stop_voice=False)

    def _cmd_speed(self, label: str) -> Dict:
        if self.vout.set_speed(label):
            return _r(said=f"Speed set to {label}.")
        return _r(said=f"Options: {', '.join(SPEED_RATES.keys())}")

    def _cmd_setvoice(self, key: str) -> Dict:
        if self.vout.set_voice(key):
            return _r(said=f"Voice changed to {VOICES[key]}.")
        return _r(said=f"Options: {', '.join(VOICES.keys())}")

    # ============================================================== #
    #  COACHING HANDLERS                                               #
    # ============================================================== #
    def _cmd_feedback(self) -> Dict:
        if not self.last_user_text:
            return _r(said="Say something first so I can analyse it.")
        ev = ui.thinking("Analysing your communication")
        fb = self.brain.coach_feedback(self.last_user_text)
        ev.set()
        self.feedback_count += 1
        return _r(box=fb, title="Communication Coach",
                  color=C.COACH, said="Feedback ready.")

    def _cmd_vocab(self, word: str) -> Dict:
        if not word:
            return _r(said="Usage: /vocab <word>")
        ev    = ui.thinking(f"Building vocab: {word}")
        reply = self.brain.vocabulary(word)
        ev.set()
        if word not in self.vocab_learned:
            self.vocab_learned.append(word)
        return _r(box=reply, title=f"Vocabulary: {word}",
                  color=C.COACH, said=f"The word is: {word}.  {word}.")

    def _cmd_topic(self) -> Dict:
        ev    = ui.thinking("Generating topic")
        topic = self.brain.generate_topic()
        ev.set()
        self.brain.history.append(AIMessage_stub(topic))
        return _r(box=topic, title="Practice Topic",
                  color=C.SYLVI, said="Here is your practice topic.")

    def _cmd_challenge(self) -> Dict:
        ev = ui.thinking("Creating challenge")
        ch = self.brain.daily_challenge()
        ev.set()
        return _r(box=ch, title="Daily Challenge",
                  color=C.WARN, said="Here is your daily challenge.")

    def _cmd_roleplay(self) -> Dict:
        print(f"\n{C.INFO}  Roleplay scenario examples:{C.RESET}")
        print(f"{C.DIM}  job interview, restaurant, doctor visit, "
              f"business meeting, first date{C.RESET}")
        scenario = input("  Scenario: ").strip()
        if not scenario:
            scenario = "a friendly conversation at a coffee shop"
        self.roleplay_scenario  = scenario
        self.roleplay_history   = []
        ev                      = ui.thinking("Setting up roleplay")
        opening                 = self.brain.roleplay_start(scenario)
        ev.set()

        print(f"\n{C.WARN}  {'='*54}{C.RESET}")
        print(f"{C.WARN}  ROLEPLAY: {scenario}{C.RESET}")
        print(f"{C.WARN}  Type /stoproleplay to exit.{C.RESET}")
        print(f"{C.WARN}  {'='*54}{C.RESET}\n")

        self.roleplay_active = True
        self.roleplay_history.append(_ai_msg(opening))
        return _r(said=opening)

    def _cmd_stoproleplay(self) -> Dict:
        self.roleplay_active  = False
        self.roleplay_history = []
        self.active_agent     = "chat"
        return _r(said="Roleplay ended. Great practice!")

    # ============================================================== #
    #  SESSION HANDLERS                                                #
    # ============================================================== #
    def _cmd_stats(self) -> Dict:
        mins = int((datetime.now() - self.session_start).total_seconds() / 60)
        tier_label = {1: "LangChain DDG", 2: "duckduckgo-search", 3: "HTML scraper"}
        info = (
            f"Duration  : {mins} min\n"
            f"Exchanges : {self.exchange_count}\n"
            f"Feedback  : {self.feedback_count}\n"
            f"Vocab     : {len(self.vocab_learned)} words\n"
            f"Agent     : {self.active_agent}\n"
            f"Input     : {'voice+text' if self.vin.enabled else 'text'}\n"
            f"Search    : Tier {self.search.tier}  "
            f"({tier_label.get(self.search.tier, '')})"
        )
        return _r(box=info, title="Session Stats", color=C.INFO, said="")

    def _cmd_summary(self) -> Dict:
        mins = int((datetime.now() - self.session_start).total_seconds() / 60)
        ev   = ui.thinking("Writing summary")
        summ = self.brain.session_summary({
            "duration" : f"{mins} min",
            "exchanges": self.exchange_count,
            "feedback" : self.feedback_count,
            "vocab"    : ", ".join(self.vocab_learned) or "none",
            "mode"     : "voice+text" if self.vin.enabled else "text",
        })
        ev.set()
        return _r(box=summ, title="Session Summary", color=C.COACH, said="")

    def _cmd_save(self) -> Dict:
        fname = f"sylvi_session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(fname, "w") as f:
            json.dump(self.session_log, f, indent=2)
        return _r(said=f"Session saved to {fname}")

    def _cmd_quit(self) -> Dict:
        return _r(said="__QUIT__")

    # ============================================================== #
    #  MUSIC HANDLERS                                                  #
    # ============================================================== #
    def _cmd_play(self, query: str) -> Dict:
        ev = ui.thinking(f"Finding on YouTube: {query}")
        r  = self.music.play(query)
        ev.set()
        if not r["ok"]:
            return _r(said=f"Music error: {r['error']}", agent="music")
        return _r(said=r["msg"], agent="music")

    def _cmd_queue(self, cmd: str) -> Dict:
        low = cmd.lower()
        if low.startswith("/queue add "):
            query = cmd[11:].strip()
            ev    = ui.thinking(f"Finding: {query}")
            r     = self.music.queue_add(query)
            ev.set()
            return _r(said=r.get("msg", r.get("error","")), agent="music")
        if low in ("/queue list", "/queue"):
            return _r(said=self.music.list_queue(), agent="music")
        if low == "/queue clear":
            return _r(said=self.music.clear_queue(), agent="music")
        return _r(said="Usage: /queue add <song>  |  /queue list  |  /queue clear")

    # ============================================================== #
    #  SYSTEM HANDLERS                                                 #
    # ============================================================== #
    def _cmd_install(self, app: str) -> Dict:
        apps = [a.strip() for a in app.split(",")]
        if len(apps) > 1:
            results = self.system.install_multiple(apps)
            lines   = [f"  {'ok' if r['ok'] else 'fail'}  {r.get('msg', r.get('error',''))}"
                       for r in results]
            return _r(said="\n".join(lines), agent="system")
        r = self.system.install(app)
        return _r(said=r.get("msg", r.get("error","")), agent="system")

    def _cmd_open(self, target: str) -> Dict:
        t = target.lower()
        # URL
        if target.startswith("http") or (
            "." in target and "/" not in target and " " not in target
        ):
            r = self.system.open_url(target)
        # code file
        elif any(target.endswith(e) for e in (".py",".js",".ts",".json",".md",".txt")):
            r = self.system.open_vscode(target)
        # folder path
        elif "/" in target or "\\" in target:
            r = self.system.open_folder(target)
        else:
            r = self.system.open_app(target)
        return _r(said=r.get("msg", r.get("error","")), agent="system")

    def _cmd_setup(self, preset: str) -> Dict:
        # VS Code extension preset?
        if preset in VSCODE_EXTS:
            ev = ui.thinking(f"Installing VS Code extensions: {preset}")
            r  = self.system.install_vscode_extensions(preset)
            ev.set()
            return _r(said=r.get("msg", r.get("error","")), agent="system")
        # Dev environment preset
        ev = ui.thinking(f"Setting up: {preset}")
        r  = self.system.setup_dev_env(preset)
        ev.set()
        lines = [
            f"  {'ok' if re['ok'] else 'fail'}  {re['app']:<20} {re['msg']}"
            for re in r.get("results", [])
        ]
        return _r(
            box   = "\n".join(lines) if lines else r.get("error",""),
            title = f"Setup: {preset}",
            said  = r.get("msg", r.get("error","")),
            color = C.LIFE,
            agent = "system",
        )

    # ============================================================== #
    #  VSCODE HANDLER                                                  #
    # ============================================================== #
    def _cmd_vscode(self, cmd: str) -> Dict:
        parts = cmd.split(None, 2)
        sub   = parts[1].lower() if len(parts) > 1 else "help"

        if sub == "setup":
            ev  = ui.thinking("Setting up VS Code + Sylvi AI extension")
            msg = self.vscode.full_setup(self.brain)
            ev.set()
            return _r(said=msg, agent="code")

        if sub == "server":
            self.vscode.start_server(self.brain)
            return _r(said=f"AI server running on http://localhost:{self.vscode.SERVER_PORT}", agent="code")

        if sub == "extension":
            ev = ui.thinking("Generating VS Code extension")
            r  = self.vscode.generate_extension()
            ev.set()
            if not r["ok"]:
                return _r(said=r["error"])
            ev2 = ui.thinking("Installing extension into VS Code")
            r2  = self.vscode.install_extension()
            ev2.set()
            return _r(said=r2.get("msg", r2.get("error","")), agent="code")

        if sub == "settings":
            r = self.vscode.apply_settings()
            return _r(said=r.get("msg", r.get("error","")), agent="code")

        if sub == "open":
            path = parts[2].strip() if len(parts) > 2 else "."
            r    = self.system.open_vscode(path)
            return _r(said=r.get("msg", r.get("error","")), agent="code")

        if sub == "extensions":
            preset = parts[2].strip() if len(parts) > 2 else "python"
            ev     = ui.thinking(f"Installing VS Code extensions: {preset}")
            r      = self.system.install_vscode_extensions(preset)
            ev.set()
            return _r(said=r.get("msg", r.get("error","")), agent="code")

        # help
        lines = [
            "VS Code commands:",
            "  /vscode setup              Full setup: server + extension + settings",
            "  /vscode server             Start Sylvi AI server (port 8765)",
            "  /vscode extension          Generate + install the VS Code extension",
            "  /vscode settings           Apply recommended settings.json",
            "  /vscode open [path]        Open VS Code at a folder",
            "  /vscode extensions python  Install extension preset",
            "  Presets: python  web  git  ai  themes  utils",
            "",
            "Inside VS Code after setup:",
            "  Ctrl+Shift+S              Open Sylvi AI chat panel",
            "  Right-click selection     Sylvi: Explain / Fix Code",
            "  Ctrl+Shift+P              Sylvi: Generate Code / Review File",
        ]
        return _r(said="\n".join(lines), agent="code")

    # ============================================================== #
    #  SMART AUTO-ROUTING  (voice-aware)                              #
    # ============================================================== #
    def _smart_dispatch(self, user_input: str) -> Dict:
        self.exchange_count += 1
        t = user_input.lower().strip()

        # ---- MUSIC (voice triggers) ------------------------------ #
        _MUSIC_PLAY = re.compile(
            r"^(play|stream|put on|start playing|i want to listen to|"
            r"play some|play me|queue up)\s+(.+)", re.I
        )
        _MUSIC_CTRL = {
            r"\b(next|skip|next song|skip this)\b"     : lambda: self.music.next_track(),
            r"\b(pause|pause (the )?music)\b"          : lambda: self.music.pause(),
            r"\b(resume|unpause|continue playing)\b"   : lambda: self.music.resume(),
            r"\b(stop|stop (the )?music|turn off music)\b": lambda: self.music.stop(),
            r"\b(what'?s? playing|now playing|current song)\b": lambda: self.music.now_playing(),
        }
        if not self.roleplay_active:
            m = _MUSIC_PLAY.match(t)
            if m:
                query = m.group(2).strip()
                ev = ui.thinking(f"Searching YouTube: {query}")
                r  = self.music.play(query)
                ev.set()
                self.active_agent = "music"
                return _r(said=r.get("msg", r.get("error","")), agent="music")

            for pattern, action in _MUSIC_CTRL.items():
                if re.search(pattern, t):
                    self.active_agent = "music"
                    return _r(said=action(), agent="music")

            # volume by voice:  "set volume to 60" / "volume 80"
            vm = re.search(r"\bvolume\b.*?(\d{1,3})", t)
            if vm:
                return _r(said=self.music.set_volume(int(vm.group(1))), agent="music")

        # ---- SYSTEM (voice triggers) ----------------------------- #
        _OPEN = re.compile(
            r"^(open|launch|start|run|fire up)\s+(.+?)(\s+for me)?$", re.I
        )
        _INSTALL = re.compile(
            r"^(install|download and install|get me|set up)\s+(.+?)(\s+for me)?$", re.I
        )
        _KILL = re.compile(
            r"^(close|kill|quit|shut down|end)\s+(.+?)(\s+please)?$", re.I
        )
        if not self.roleplay_active:
            m = _OPEN.match(t)
            if m:
                target = m.group(2).strip()
                # don't capture generic words
                if target not in ("it","that","this","the app","an app","something"):
                    result = self._cmd_open(target)
                    self.active_agent = "system"
                    return result

            m = _INSTALL.match(t)
            if m:
                app = m.group(2).strip()
                if app not in ("it","that","this","something"):
                    result = self._cmd_install(app)
                    self.active_agent = "system"
                    return result

            m = _KILL.match(t)
            if m:
                app = m.group(2).strip()
                if app not in ("it","that","this"):
                    r = self.system.kill_app(app)
                    self.active_agent = "system"
                    return _r(said=r.get("msg", r.get("error","")), agent="system")

            # setup dev environment by voice
            setup_m = re.search(r"set\s?up\s+(my\s+)?([\w\-]+)\s+(dev|development|environment)", t)
            if setup_m:
                preset = setup_m.group(2).strip()
                return self._cmd_setup(preset)

        # ---- WEB ------------------------------------------------- #
        route = self.brain.route(user_input)
        if route == "web" and not self.roleplay_active:
            query   = re.sub(
                r"(search for|look up|find info about|browse|tell me about)",
                "", user_input, flags=re.I
            ).strip()
            ev      = ui.thinking(f"Searching: {query}")
            results = self.search.search(query)
            ev.set()
            ev2     = ui.thinking("Summarising")
            summary = self.brain.summarize_search_results(query, results)
            ev2.set()
            self._log("auto_search", query=query)
            self.active_agent = "web"
            return _r(said=summary, agent="web")

        # ---- WEATHER --------------------------------------------- #
        if route == "daily_weather" and not self.roleplay_active:
            m    = re.search(r"weather\s+(?:in\s+|for\s+)?(.+?)(?:\?|$)", user_input, re.I)
            city = m.group(1).strip() if m else "London"
            return self._cmd_weather(city)

        # ---- TIME ------------------------------------------------ #
        if route == "daily_time" and not self.roleplay_active:
            return self._cmd_time()

        # ---- CALC ------------------------------------------------ #
        if route == "daily_calc" and not self.roleplay_active:
            m = re.search(r"[\d\s+\-*/().,^%]+", user_input)
            if m:
                return _r(said=self.daily.calculate(m.group().strip()), agent="daily")

        # ---- FILE READ ------------------------------------------- #
        if route == "file" and not self.roleplay_active:
            m = re.search(r"[\w\-./]+\.\w+", user_input)
            if m:
                fdata = self.fm.read_file(m.group())
                if fdata["ok"]:
                    ev       = ui.thinking("Analysing")
                    analysis = self.brain.analyze_file(fdata, user_input)
                    ev.set()
                    self.active_agent = "file"
                    return _r(said=analysis, agent="File")

        # ---- FILE CREATE ----------------------------------------- #
        if route == "file_create" and not self.roleplay_active:
            fn_m  = re.search(r"[\w\-./]+\.\w+", user_input)
            dir_m = re.search(
                r"(?:folder|directory|dir)\s+[\"']?([\w\-./]+)[\"']?",
                user_input, re.I
            )
            if fn_m:
                r = self.fm.create_file(fn_m.group(), "")
                self.active_agent = "file"
                return _r(said=_ok(r), agent="file")
            if dir_m:
                r = self.fm.create_folder(dir_m.group(1))
                self.active_agent = "file"
                return _r(said=_ok(r), agent="file")

        # ---- CHAT / ROLEPLAY FALLBACK ---------------------------- #
        ev = ui.thinking()
        if self.roleplay_active:
            reply = self.brain.roleplay_continue(
                self.roleplay_scenario, user_input, self.roleplay_history
            )
        else:
            reply = self.brain.chat(user_input)
            self.active_agent = "chat"
        ev.set()

        self._log(
            "roleplay" if self.roleplay_active else "chat",
            user=user_input, reply=reply
        )
        return _r(said=reply, agent="Sylvi")

    # ============================================================== #
    #  INTERNAL HELPERS                                                #
    # ============================================================== #
    @staticmethod
    def _multiline_input() -> str:
        lines = []
        while True:
            line = input()
            if line == "<<<END":
                break
            lines.append(line)
        return "\n".join(lines)

    def _log(self, event_type: str, **kwargs) -> None:
        entry = {"type": event_type, "ts": datetime.now().isoformat()}
        entry.update(kwargs)
        self.session_log.append(entry)


# ------------------------------------------------------------------ #
#  SHIMS  (avoid importing langchain in router)                       #
# ------------------------------------------------------------------ #
from langchain.schema import AIMessage as _LCAIMessage

def _ai_msg(content: str) -> _LCAIMessage:
    return _LCAIMessage(content=content)

def AIMessage_stub(content: str) -> _LCAIMessage:
    return _LCAIMessage(content=content)