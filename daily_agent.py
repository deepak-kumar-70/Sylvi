"""
daily_agent.py
--------------
Daily life utilities:
  - Current date / time
  - Weather  (wttr.in - no API key required)
  - Reminders  (background thread, fires a terminal bell)
  - Math calculator  (safe eval)
  - Unit conversions
  - System information
"""

import os
import re
import sys
import json
import socket
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import quote_plus
from urllib.request import urlopen, Request

from config import C

try:
    import requests as _requests
    REQUESTS_OK = True
except ImportError:
    REQUESTS_OK = False


class DailyAgent:
    """Stateful daily life utilities."""

    def __init__(self) -> None:
        self._reminders: list = []
        t = threading.Thread(target=self._reminder_loop, daemon=True)
        t.start()

    # -------------------------------------------------------------- #
    #  TIME                                                            #
    # -------------------------------------------------------------- #
    def get_time(self) -> str:
        return datetime.now().strftime("%A, %B %d, %Y  -  %I:%M %p")

    # -------------------------------------------------------------- #
    #  WEATHER                                                         #
    # -------------------------------------------------------------- #
    def get_weather(self, city: str) -> Dict[str, Any]:
        """Fetch weather from wttr.in - free, no key needed."""
        try:
            url = f"https://wttr.in/{quote_plus(city)}?format=j1"
            if REQUESTS_OK:
                data = _requests.get(url, timeout=8).json()
            else:
                with urlopen(Request(url), timeout=8) as r:
                    data = json.loads(r.read().decode())

            cur  = data["current_condition"][0]
            area = data["nearest_area"][0]
            return {
                "ok"       : True,
                "location" : f"{area['areaName'][0]['value']}, {area['country'][0]['value']}",
                "temp_c"   : cur["temp_C"],
                "temp_f"   : cur["temp_F"],
                "feels_c"  : cur["FeelsLikeC"],
                "humidity" : cur["humidity"],
                "desc"     : cur["weatherDesc"][0]["value"],
                "wind_kmph": cur["windspeedKmph"],
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # -------------------------------------------------------------- #
    #  REMINDERS                                                       #
    # -------------------------------------------------------------- #
    def add_reminder(self, text: str, minutes: int) -> str:
        due = datetime.now() + timedelta(minutes=minutes)
        self._reminders.append({"text": text, "due": due, "fired": False})
        return f"Reminder set: '{text}'  in {minutes} min  ({due.strftime('%I:%M %p')})"

    def _reminder_loop(self) -> None:
        while True:
            now = datetime.now()
            for r in self._reminders:
                if not r["fired"] and now >= r["due"]:
                    r["fired"] = True
                    print(f"\n{C.WARN}{C.BOLD}  [REMINDER] {r['text']}{C.RESET}\n")
                    print("\a", end="", flush=True)  # terminal bell
            threading.Event().wait(30)

    # -------------------------------------------------------------- #
    #  CALCULATOR                                                      #
    # -------------------------------------------------------------- #
    def calculate(self, expr: str) -> str:
        try:
            safe = re.sub(r"[^0-9+\-*/().,% ^]", "", expr)
            safe = safe.replace("^", "**").replace("%", "/100")
            result = eval(
                safe,
                {"__builtins__": {}},
                {"abs": abs, "round": round, "min": min,
                 "max": max, "pow": pow, "sum": sum},
            )
            return f"{expr}  =  {result}"
        except Exception as e:
            return f"Cannot calculate '{expr}':  {e}"

    # -------------------------------------------------------------- #
    #  UNIT CONVERSIONS                                                #
    # -------------------------------------------------------------- #
    _CONV: Dict = {
        ("km",    "miles") : 0.621371,   ("miles", "km")    : 1.60934,
        ("m",     "ft")    : 3.28084,    ("ft",    "m")     : 0.3048,
        ("cm",    "in")    : 0.393701,   ("in",    "cm")    : 2.54,
        ("kg",    "lbs")   : 2.20462,    ("lbs",   "kg")    : 0.453592,
        ("g",     "oz")    : 0.035274,   ("oz",    "g")     : 28.3495,
        ("l",     "gal")   : 0.264172,   ("gal",   "l")     : 3.78541,
        ("ml",    "floz")  : 0.033814,   ("floz",  "ml")    : 29.5735,
    }

    def convert(self, value: float, frm: str, to: str) -> str:
        key = (frm.lower(), to.lower())
        if key in self._CONV:
            result = value * self._CONV[key]
            return f"{value} {frm}  =  {result:.4f} {to}"
        # temperature shortcuts
        f2, t2 = frm.lower()[:1], to.lower()[:1]
        if f2 == "c" and t2 == "f":
            return f"{value} C  =  {value * 9/5 + 32:.1f} F"
        if f2 == "f" and t2 == "c":
            return f"{value} F  =  {(value - 32) * 5/9:.1f} C"
        if f2 == "c" and t2 == "k":
            return f"{value} C  =  {value + 273.15:.2f} K"
        if f2 == "k" and t2 == "c":
            return f"{value} K  =  {value - 273.15:.2f} C"
        return f"Conversion from {frm} to {to} is not supported."

    # -------------------------------------------------------------- #
    #  SYSTEM INFO                                                     #
    # -------------------------------------------------------------- #
    def sysinfo(self) -> str:
        import platform
        return (
            f"OS       : {platform.system()} {platform.release()}\n"
            f"Python   : {sys.version.split()[0]}\n"
            f"Hostname : {socket.gethostname()}\n"
            f"CWD      : {os.getcwd()}\n"
            f"Home     : {Path.home()}"
        )