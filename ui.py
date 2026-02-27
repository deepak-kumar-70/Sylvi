"""
ui.py
-----
Terminal display: banner, boxes, spinner, status bar,
typed-text printing, and the help menu.
No business logic lives here.
"""

import sys
import time
import threading
from config import C, APP_VERSION


# ------------------------------------------------------------------ #
#  BANNER                                                              #
# ------------------------------------------------------------------ #
def banner() -> None:
    print(f"""
{C.SYLVI}{C.BOLD}
  +-------------------------------------------------+
  |   SYLVI  -  Multi-Agent AI Life Assistant  v{APP_VERSION}  |
  +-------------------------------------------------+
  |   Voice  |  Web Search  |  Code  |  Files  |  Life  |
  +-------------------------------------------------+
{C.RESET}""")


# ------------------------------------------------------------------ #
#  HELP MENU                                                           #
# ------------------------------------------------------------------ #
def show_help() -> None:
    w = 60
    line = "-" * w
    print(f"\n{C.HDR}{line}{C.RESET}")
    print(f"{C.BOLD}  SYLVI COMMANDS{C.RESET}")
    print(f"{C.HDR}{line}{C.RESET}")

    sections = [
        (C.WEB, "WEB SEARCH", [
            ("/search <query>",         "Search web (LangChain DDG + fallbacks)"),
            ("/browse <url>",           "Fetch and summarize any URL"),
            ("/news <topic>",           "Latest news on a topic"),
        ]),
        (C.CODE, "CODE AGENT", [
            ("/code <file>",            "Full code review"),
            ("/fix <file>",             "Find bugs and suggest fixes"),
            ("/explain <file>",         "Explain what the code does"),
            ("/project [dir]",          "Scan project structure"),
            ("/clipboard",              "Analyze code from clipboard"),
        ]),
        (C.FILE, "FILE MANAGER", [
            ("/touch <file>",           "Create empty file"),
            ("/newfile <file>",         "Create file (AI writes content)"),
            ("/mkdir <dir>",            "Create directory or nested path"),
            ("/read <file>",            "Read and summarize a file"),
            ("/cat <file>",             "Print raw file content"),
            ("/ls [dir] [-r]",          "List directory (-r recursive)"),
            ("/edit <file>",            "Edit: replace / append / AI-rewrite"),
            ("/append <file>",          "Append text to end of file"),
            ("/delete <file>",          "Delete a file (with confirmation)"),
            ("/rmdir <dir> [-f]",       "Delete folder (-f forces non-empty)"),
            ("/rename <old> <new>",     "Rename or move file or folder"),
            ("/copy <src> <dst>",       "Copy file or folder"),
            ("/grep <pattern> [dir]",   "Search pattern across files"),
        ]),
        (C.LIFE, "DAILY LIFE", [
            ("/weather <city>",         "Current weather (no API key needed)"),
            ("/time",                   "Current date and time"),
            ("/remind <n> <text>",      "Set reminder in n minutes"),
            ("/calc <expression>",      "Calculator  e.g.  15% of 4500"),
            ("/convert <v> <f> <t>",    "Unit conversion  e.g. 100 km miles"),
            ("/sysinfo",                "System information"),
        ]),
        (C.SYLVI, "VOICE AND CONVERSATION", [
            ("/feedback",               "Coach analyzes your last message"),
            ("/vocab <word>",           "Deep-learn a vocabulary word"),
            ("/topic",                  "Get a conversation practice topic"),
            ("/challenge",              "Daily communication challenge"),
            ("/roleplay",               "Start a roleplay practice scenario"),
            ("/stoproleplay",           "Exit roleplay mode"),
            ("/voice",                  "Toggle Sylvi voice on/off"),
            ("/mic",                    "Toggle microphone input on/off"),
            ("/speed fast|normal|slow", "Adjust speech rate"),
            ("/setvoice neerja|ava|aria|jenny", "Change voice"),
        ]),
        (C.INFO, "SESSION", [
            ("/stats",                  "Session statistics"),
            ("/summary",                "Full session summary"),
            ("/save",                   "Save conversation log to JSON"),
            ("/help",                   "This help menu"),
            ("/quit",                   "End session"),
        ]),
    ]

    for color, title, cmds in sections:
        print(f"\n{color}{C.BOLD}  {title}{C.RESET}")
        for cmd, desc in cmds:
            print(f"  {C.BOLD}{cmd:<36}{C.RESET}{C.DIM}{desc}{C.RESET}")

    print(f"\n{C.DIM}  Tip: just type naturally.")
    print(f"  'search Python tips'  /  'weather in Delhi'")
    print(f"  'read main.py'        /  'create folder myproject'")
    print(f"  Sylvi routes automatically.{C.RESET}\n")
    print(f"{C.HDR}{line}{C.RESET}\n")


# ------------------------------------------------------------------ #
#  TYPED TEXT OUTPUT                                                   #
# ------------------------------------------------------------------ #
def say(text: str, agent: str = "Sylvi") -> None:
    """Print text with a light typing effect, labelled by agent."""
    colors = {
        "Sylvi" : C.SYLVI,
        "Web"   : C.WEB,
        "Code"  : C.CODE,
        "Daily" : C.LIFE,
        "File"  : C.FILE,
        "Coach" : C.COACH,
    }
    color = colors.get(agent, C.SYLVI)
    print(f"\n{color}{C.BOLD} {agent} >{C.RESET} {color}", end="", flush=True)
    for ch in text:
        print(ch, end="", flush=True)
        time.sleep(0.008)
    print(C.RESET + "\n")


# ------------------------------------------------------------------ #
#  BOXED OUTPUT                                                        #
# ------------------------------------------------------------------ #
def box(text: str, title: str = "", color: str = C.COACH, width: int = 62) -> None:
    """Print text inside a plain-ASCII box."""
    t   = f" {title} " if title else ""
    pad = max(0, width - len(t))
    top = f"+{'-' * (pad // 2)}{t}{'-' * (pad - pad // 2)}+"
    sep = f"+{'-' * width}+"

    print(f"\n{color}{top}{C.RESET}")
    for raw_line in text.split("\n"):
        line = raw_line
        while len(line) > width - 2:
            print(f"{color}| {line[:width-2]:<{width-2}} |{C.RESET}")
            line = "  " + line[width - 2:]
        print(f"{color}| {line:<{width-2}} |{C.RESET}")
    print(f"{color}{sep}{C.RESET}\n")


# ------------------------------------------------------------------ #
#  SPINNER                                                             #
# ------------------------------------------------------------------ #
def _spin_worker(msg: str, stop_ev: threading.Event) -> None:
    frames = r"-\|/"
    i = 0
    while not stop_ev.is_set():
        print(f"\r{C.DIM}{frames[i % len(frames)]} {msg}...{C.RESET}",
              end="", flush=True)
        time.sleep(0.1)
        i += 1
    print(f"\r{' ' * (len(msg) + 8)}\r", end="", flush=True)


def thinking(msg: str = "Thinking") -> threading.Event:
    """Start a spinner and return its stop event."""
    ev = threading.Event()
    threading.Thread(target=_spin_worker, args=(msg, ev), daemon=True).start()
    return ev


# ------------------------------------------------------------------ #
#  STATUS BAR                                                          #
# ------------------------------------------------------------------ #
def status_bar(voice_on: bool, mic_on: bool, count: int, agent: str) -> None:
    agent_colors = {
        "chat"  : C.SYLVI,
        "web"   : C.WEB,
        "code"  : C.CODE,
        "daily" : C.LIFE,
        "file"  : C.FILE,
    }
    ac    = agent_colors.get(agent, C.SYLVI)
    v_str = f"{C.INFO}voice:on{C.RESET}"  if voice_on else f"{C.DIM}voice:off{C.RESET}"
    m_str = f"{C.MIC}mic:on{C.RESET}"    if mic_on   else f"{C.DIM}mic:off{C.RESET}"
    print(f"{C.DIM}--- {ac}{agent.upper()}{C.RESET} "
          f"{C.DIM}|{C.RESET} {v_str} "
          f"{C.DIM}|{C.RESET} {m_str} "
          f"{C.DIM}| msg #{count} ---{C.RESET}")


# ------------------------------------------------------------------ #
#  SMALL HELPERS                                                       #
# ------------------------------------------------------------------ #
def result_msg(ok: bool, msg: str, error: str = "") -> None:
    """Print a simple ok/fail line."""
    if ok:
        print(f"{C.COACH}  [ok] {msg}{C.RESET}")
    else:
        print(f"{C.ERR}  [error] {error}{C.RESET}")