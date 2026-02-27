"""
voice_out.py
------------
Text-to-Speech engine.
Primary  : Microsoft Edge TTS  (edge-tts)
Fallback : gTTS
Sentences are synthesised and played in chunks so the first
words reach the speaker before the whole response is ready.
"""

import os
import re
import sys
import time
import asyncio
import tempfile
import threading
import subprocess
from typing import List, Optional

from config import C, VOICES, DEFAULT_VOICE, DEFAULT_RATE, DEFAULT_PITCH, SPEED_RATES

# ------------------------------------------------------------------ #
#  OPTIONAL IMPORTS                                                    #
# ------------------------------------------------------------------ #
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

try:
    import pygame
    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=256)
    PYGAME_OK = True
except Exception:
    PYGAME_OK = False


# ------------------------------------------------------------------ #
#  ENGINE                                                              #
# ------------------------------------------------------------------ #
class VoiceOut:
    """
    Non-blocking TTS.
    Call speak(text) and the response prints to screen instantly;
    the audio plays in a background thread.
    """

    def __init__(
        self,
        voice: str = DEFAULT_VOICE,
        rate:  str = DEFAULT_RATE,
        pitch: str = DEFAULT_PITCH,
    ) -> None:
        self.voice_name = VOICES.get(voice, VOICES[DEFAULT_VOICE])
        self.rate       = rate
        self.pitch      = pitch
        self.enabled    = True
        self._lock      = threading.Lock()
        self._tmp       = tempfile.mkdtemp(prefix="sylvi_tts_")

        if EDGE_TTS_OK:
            self.engine = "edge"
        elif GTTS_OK:
            self.engine = "gtts"
        else:
            self.engine = None

        if self.engine:
            print(f"{C.INFO}  Voice out  : {self.engine.upper()} "
                  f"-> {self.voice_name}  rate={self.rate}{C.RESET}")
        else:
            print(f"{C.WARN}  Voice out  : no TTS engine found (text only){C.RESET}")
            print(f"{C.DIM}  Install:  pip install edge-tts pygame{C.RESET}")

    # -------------------------------------------------------------- #
    #  PUBLIC                                                          #
    # -------------------------------------------------------------- #
    def speak(self, text: str, wait: bool = False) -> None:
        """Speak text. Non-blocking by default."""
        if not self.enabled or not self.engine:
            return
        clean = self._clean(text)
        if not clean:
            return
        sentences = self._split(clean)
        t = threading.Thread(target=self._speak_all, args=(sentences,), daemon=True)
        t.start()
        if wait:
            t.join()

    def stop(self) -> None:
        if PYGAME_OK:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

    def set_speed(self, label: str) -> bool:
        """Set rate by label ('fast', 'normal', 'slow', 'very slow')."""
        if label in SPEED_RATES:
            self.rate = SPEED_RATES[label]
            return True
        return False

    def set_voice(self, key: str) -> bool:
        if key in VOICES:
            self.voice_name = VOICES[key]
            return True
        return False

    # -------------------------------------------------------------- #
    #  PRIVATE                                                         #
    # -------------------------------------------------------------- #
    @staticmethod
    def _clean(text: str) -> str:
        """Strip ANSI codes, markdown symbols, URLs, excess whitespace."""
        t = re.sub(r"\033\[[0-9;]*m", "", text)
        t = re.sub(r"[*_`~#\[\]|]",  "", t)
        t = re.sub(r"https?://\S+",   "", t)
        t = re.sub(r"\s+",            " ", t).strip()
        return t[:500]

    @staticmethod
    def _split(text: str, max_chunk: int = 160) -> List[str]:
        """Split into sentence-sized chunks for lower first-word latency."""
        parts  = re.split(r"(?<=[.!?])\s+", text)
        chunks : List[str] = []
        buf    = ""
        for p in parts:
            if len(buf) + len(p) < max_chunk:
                buf = (buf + " " + p).strip()
            else:
                if buf:
                    chunks.append(buf)
                buf = p
        if buf:
            chunks.append(buf)
        return chunks or [text[:max_chunk]]

    def _speak_all(self, sentences: List[str]) -> None:
        for s in sentences:
            if self.engine == "edge":
                asyncio.run(self._edge(s))
            elif self.engine == "gtts":
                self._gtts(s)

    async def _edge(self, text: str) -> None:
        fname = os.path.join(self._tmp, f"t{int(time.time() * 1000)}.mp3")
        try:
            await edge_tts.Communicate(
                text    = text,
                voice   = self.voice_name,
                rate    = self.rate,
                pitch   = self.pitch,
                volume  = "+15%",
            ).save(fname)
            self._play(fname)
        except Exception:
            # voice fallback
            try:
                fname2 = fname.replace(".mp3", "_fb.mp3")
                await edge_tts.Communicate(
                    text=text, voice="en-IN-NeerjaNeural"
                ).save(fname2)
                self._play(fname2)
            except Exception:
                pass

    def _gtts(self, text: str) -> None:
        fname = os.path.join(self._tmp, f"t{int(time.time() * 1000)}.mp3")
        try:
            gTTS(text=text, lang="en", tld="co.in", slow=False).save(fname)
            self._play(fname)
        except Exception:
            pass

    def _play(self, path: str) -> None:
        try:
            with self._lock:
                if PYGAME_OK:
                    pygame.mixer.music.load(path)
                    pygame.mixer.music.play()
                    while pygame.mixer.music.get_busy():
                        time.sleep(0.03)
                elif sys.platform == "darwin":
                    subprocess.run(["afplay", path], capture_output=True)
                elif sys.platform.startswith("linux"):
                    for player in ("mpg123", "mpg321"):
                        try:
                            subprocess.run(
                                [player, path], capture_output=True, check=True
                            )
                            break
                        except Exception:
                            continue
                elif sys.platform == "win32":
                    import winsound
                    winsound.PlaySound(path, winsound.SND_FILENAME)
        except Exception:
            pass
        finally:
            try:
                os.remove(path)
            except Exception:
                pass