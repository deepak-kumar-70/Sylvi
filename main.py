
import os
import sys
import json
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

from config import C, APP_NAME, APP_VERSION, LOG_PREFIX
from brain import SylviBrain
from voice_out import VoiceOut
from voice_in import VoiceIn
from search_engine import SearchEngine
from file_manager import FileManager
from daily_agent import DailyAgent
from router import Router
import ui


# ------------------------------------------------------------------ #
#  STARTUP                                                             #
# ------------------------------------------------------------------ #
def _get_api_key() -> str:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if key:
        print(f"{C.CODE}  API key loaded from .env{C.RESET}")
        return key
    print(f"{C.WARN}  GROQ_API_KEY not found in .env{C.RESET}")
    key = input(f"  Enter Groq API key: ").strip()
    if not key:
        print(f"{C.ERR}  API key required.  Get a free key at console.groq.com{C.RESET}")
        sys.exit(1)
    return key


def _init() -> Router:
    """Initialise all components and return a ready Router."""
    groq_key = _get_api_key()
    print()

    voice_out = VoiceOut()
    voice_in  = VoiceIn()
    search    = SearchEngine()
    fm        = FileManager()
    daily     = DailyAgent()
    brain     = SylviBrain(api_key=groq_key)

    print(f"{C.FILE}  File manager: create / read / edit / delete / list{C.RESET}")
    print(f"{C.LIFE}  Daily agent : weather / reminders / calculator{C.RESET}")

    return Router(
        brain  = brain,
        search = search,
        fm     = fm,
        daily  = daily,
        vout   = voice_out,
        vin    = voice_in,
    )


# ------------------------------------------------------------------ #
#  INPUT                                                               #
# ------------------------------------------------------------------ #
def _get_input(router: Router) -> str | None:
    """
    Read user input.
    If mic mode is active, pressing Enter with no text triggers recording.
    Returns the input string, or None to skip this iteration.
    """
    if router.mic_mode and router.vin.enabled:
        print(f"{C.USER}{C.BOLD} You > {C.RESET}{C.DIM}[Enter to speak, or type]{C.RESET}")
        raw = input(f"{C.USER} {C.RESET}").strip()
        if raw == "":
            spoken = router.vin.listen()
            if spoken:
                print(f"{C.USER}{C.BOLD} You >{C.RESET} {C.INFO}[mic] \"{spoken}\"{C.RESET}")
                return spoken
            print(f"{C.DIM}  (no speech detected){C.RESET}\n")
            return None
        return raw

    return input(f"{C.USER}{C.BOLD} You > {C.RESET}").strip()


# ------------------------------------------------------------------ #
#  OUTPUT                                                              #
# ------------------------------------------------------------------ #
def _handle_result(result: dict, router: Router) -> bool:
    """
    Apply a result dict from the router.
    Returns False if the session should end.
    """
    if result["said"] == "__QUIT__":
        return False

    if result.get("stop_voice", True):
        router.vout.stop()

    # box output first (no TTS for box content)
    if result.get("box"):
        ui.box(result["box"], result.get("title", ""),
               result.get("color", C.COACH))

    # spoken / typed output
    if result.get("said"):
        agent = result.get("agent", "Sylvi")
        # Capitalise agent name for display
        display = agent.capitalize() if agent else "Sylvi"
        ui.say(result["said"], display)
        router.vout.speak(result["said"])   # non-blocking

    return True


# ------------------------------------------------------------------ #
#  QUIT SEQUENCE                                                       #
# ------------------------------------------------------------------ #
def _quit_sequence(router: Router) -> None:
    router.vout.stop()
    mins = int((datetime.now() - router.session_start).total_seconds() / 60)

    ev = ui.thinking("Preparing session summary")
    result = router.dispatch("/summary")
    ev.set()

    if result.get("box"):
        ui.box(result["box"], result.get("title", ""), C.COACH)

    farewell = "Great session! Keep practising every day. Goodbye."
    ui.say(farewell)
    router.vout.speak(farewell, wait=True)

    fname = f"{LOG_PREFIX}{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(fname, "w") as f:
        json.dump(router.session_log, f, indent=2)
    print(f"{C.DIM}  Session log saved to {fname}{C.RESET}\n")


# ------------------------------------------------------------------ #
#  MAIN LOOP                                                           #
# ------------------------------------------------------------------ #
def main() -> None:
    ui.banner()
    router = _init()

    print(f"\n{C.CODE}  {'─' * 54}{C.RESET}")
    print(f"{C.CODE}  All systems ready.  Type /help for commands.{C.RESET}")
    print(f"{C.CODE}  {'─' * 54}{C.RESET}\n")

    # welcome message
    ev      = ui.thinking("Starting up")
    welcome = router.brain.chat(
        "Introduce yourself as Sylvi v3 - a multi-agent AI assistant "
        "with web search, file management (create/read/edit/delete), "
        "code review, daily life help, and English coaching. "
        "Ask what the user needs. Max 3 sentences. Be warm and direct."
    )
    ev.set()
    ui.say(welcome)
    router.vout.speak(welcome)

    # main loop
    while True:
        try:
            ui.status_bar(
                voice_on  = router.vout.enabled and bool(router.vout.engine),
                mic_on    = router.mic_mode and router.vin.enabled,
                count     = router.exchange_count,
                agent     = router.active_agent,
            )

            user_input = _get_input(router)
            if not user_input:
                continue

            result = router.dispatch(user_input)

            if not _handle_result(result, router):
                _quit_sequence(router)
                break

        except KeyboardInterrupt:
            print(f"\n\n{C.WARN}  Interrupted. Type /quit to end properly.{C.RESET}\n")
        except Exception as e:
            print(f"\n{C.ERR}  Error: {e}{C.RESET}\n")


if __name__ == "__main__":
    main()