"""
voice_in.py
-----------
Speech-to-Text engine.
Primary  : OpenAI Whisper  (local, free, best accuracy)
Fallback : SpeechRecognition + Google Web Speech (needs internet)
"""

import os
import sys
import time
import wave
import tempfile
import threading
from typing import Optional

from config import C

# ------------------------------------------------------------------ #
#  OPTIONAL IMPORTS                                                    #
# ------------------------------------------------------------------ #
try:
    import whisper as openai_whisper
    WHISPER_OK = True
except ImportError:
    WHISPER_OK = False

try:
    import sounddevice as sd
    import numpy as np
    SD_OK = True
except ImportError:
    SD_OK = False

try:
    import speech_recognition as sr
    SR_OK = True
except ImportError:
    SR_OK = False


# ------------------------------------------------------------------ #
#  ENGINE                                                              #
# ------------------------------------------------------------------ #
class VoiceIn:
    """
    Microphone listener.
    Returns transcribed text as a string, or None if nothing was heard.
    """

    SAMPLE_RATE = 16000

    def __init__(self) -> None:
        self.engine        : Optional[str] = None
        self.enabled       : bool          = False
        self._whisper_model                = None
        self._recognizer                   = None

        if WHISPER_OK and SD_OK:
            print(f"{C.INFO}  Voice in   : Whisper  (loading base model)...{C.RESET}",
                  end="", flush=True)
            try:
                self._whisper_model = openai_whisper.load_model("base")
                self.engine  = "whisper"
                self.enabled = True
                print(f"  ok{C.RESET}")
            except Exception as e:
                print(f"  failed ({e}){C.RESET}")

        if not self.enabled and SR_OK:
            self._recognizer = sr.Recognizer()
            self._recognizer.dynamic_energy_threshold = True
            self._recognizer.energy_threshold         = 300
            self.engine  = "sr"
            self.enabled = True
            print(f"{C.INFO}  Voice in   : SpeechRecognition (Google){C.RESET}")

        if not self.enabled:
            print(f"{C.WARN}  Voice in   : unavailable  (keyboard-only mode){C.RESET}")
            print(f"{C.DIM}  Install:  pip install openai-whisper sounddevice{C.RESET}")
            print(f"{C.DIM}         or pip install SpeechRecognition pyaudio{C.RESET}")

    # -------------------------------------------------------------- #
    #  PUBLIC                                                          #
    # -------------------------------------------------------------- #
    def listen(self, timeout: int = 8, phrase_timeout: int = 5) -> Optional[str]:
        """Record audio and return transcribed text, or None."""
        if not self.enabled:
            return None
        if self.engine == "whisper":
            return self._whisper_listen(timeout)
        return self._sr_listen(timeout, phrase_timeout)

    # -------------------------------------------------------------- #
    #  WHISPER PATH                                                    #
    # -------------------------------------------------------------- #
    def _whisper_listen(self, timeout: int) -> Optional[str]:
        try:
            print(f"\r{C.MIC}  [REC] {timeout}s ...{C.RESET} ", end="", flush=True)
            recording = sd.rec(
                int(timeout * self.SAMPLE_RATE),
                samplerate = self.SAMPLE_RATE,
                channels   = 1,
                dtype      = "float32",
            )
            for remaining in range(timeout, 0, -1):
                time.sleep(1)
                print(f"\r{C.MIC}  [REC] {remaining - 1}s ...{C.RESET} ",
                      end="", flush=True)
            sd.wait()

            print(f"\r{C.DIM}  transcribing ...{C.RESET} ", end="", flush=True)

            tmp = tempfile.mktemp(suffix=".wav")
            audio_i16 = (recording * 32767).astype(np.int16)
            with wave.open(tmp, "w") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(self.SAMPLE_RATE)
                wf.writeframes(audio_i16.tobytes())

            result = self._whisper_model.transcribe(
                tmp, language="en", fp16=False
            )
            os.remove(tmp)
            return result["text"].strip() or None

        except Exception as e:
            print(f"\r{C.ERR}  [mic error] {e}{C.RESET}")
            return None

    # -------------------------------------------------------------- #
    #  SPEECH RECOGNITION PATH                                        #
    # -------------------------------------------------------------- #
    def _sr_listen(self, timeout: int, phrase_timeout: int) -> Optional[str]:
        try:
            with sr.Microphone() as src:
                self._recognizer.adjust_for_ambient_noise(src, duration=0.4)
                print(f"\r{C.MIC}  [listening] ...{C.RESET} ", end="", flush=True)
                audio = self._recognizer.listen(
                    src,
                    timeout          = timeout,
                    phrase_time_limit= phrase_timeout,
                )
            text = self._recognizer.recognize_google(audio, language="en-IN")
            return text.strip() or None

        except sr.WaitTimeoutError:
            print(f"\r{C.DIM}  (no speech detected){C.RESET} ")
            return None
        except sr.UnknownValueError:
            print(f"\r{C.DIM}  (audio unclear){C.RESET} ")
            return None
        except Exception as e:
            print(f"\r{C.ERR}  [sr error] {e}{C.RESET}")
            return None