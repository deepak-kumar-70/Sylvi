"""
music_agent.py
--------------
YouTube Music player for Sylvi.

How it works:
  1. yt-dlp searches YouTube and extracts the best audio stream URL
  2. VLC (via python-vlc) or mpv plays the stream directly - no download needed
  3. A background thread manages the queue and auto-advances tracks

Dependencies (Windows):
    pip install yt-dlp python-vlc
    Install VLC player from https://www.videolan.org/vlc/
    OR install mpv from https://mpv.io/

Usage:
    /play lofi hip hop
    /play <youtube_url>
    /queue add <song>
    /queue list
    /queue clear
    /next
    /pause
    /resume
    /stop
    /nowplaying
    /volume 70
"""

import re
import time
import threading
import subprocess
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

from config import C

# ------------------------------------------------------------------ #
#  OPTIONAL IMPORTS                                                    #
# ------------------------------------------------------------------ #
try:
    import yt_dlp
    YTDLP_OK = True
except ImportError:
    YTDLP_OK = False

try:
    import vlc as _vlc
    VLC_OK = True
except ImportError:
    VLC_OK = False


# ------------------------------------------------------------------ #
#  MUSIC AGENT                                                         #
# ------------------------------------------------------------------ #
class MusicAgent:
    """Stream YouTube audio. No download required."""

    def __init__(self) -> None:
        self.queue       : List[Dict]    = []
        self.current     : Optional[Dict]= None
        self.is_playing  : bool          = False
        self.is_paused   : bool          = False
        self.volume      : int           = 75
        self._player                     = None
        self._vlc_instance               = None
        self._queue_lock = threading.Lock()

        # VLC setup
        if VLC_OK:
            try:
                self._vlc_instance = _vlc.Instance("--no-video --quiet")
                self._player       = self._vlc_instance.media_player_new()
                self._player.audio_set_volume(self.volume)
                self.backend = "vlc"
            except Exception:
                self.backend = "mpv"
        elif self._mpv_available():
            self.backend = "mpv"
            self._mpv_proc: Optional[subprocess.Popen] = None
        else:
            self.backend = None

        if self.backend:
            print(f"{C.INFO}  Music      : {self.backend.upper()} backend ready{C.RESET}")
        else:
            print(f"{C.WARN}  Music      : no player found{C.RESET}")
            print(f"{C.DIM}  Install VLC from videolan.org  OR  pip install python-vlc{C.RESET}")

        if not YTDLP_OK:
            print(f"{C.WARN}  yt-dlp not found.  Run: pip install yt-dlp{C.RESET}")

    # -------------------------------------------------------------- #
    #  SEARCH + PLAY                                                   #
    # -------------------------------------------------------------- #
    def play(self, query: str) -> Dict[str, Any]:
        """Search YouTube and play immediately, clearing queue."""
        if not YTDLP_OK:
            return {"ok": False, "error": "yt-dlp not installed.  Run: pip install yt-dlp"}
        if not self.backend:
            return {"ok": False, "error": "No audio player found.  Install VLC from videolan.org"}

        result = self._fetch_info(query)
        if not result["ok"]:
            return result

        with self._queue_lock:
            self.queue.clear()
            self.queue.append(result["track"])

        self._start_playback()
        return {"ok": True, "msg": f"Playing: {result['track']['title']}",
                "track": result["track"]}

    def queue_add(self, query: str) -> Dict[str, Any]:
        """Add a track to the queue without interrupting playback."""
        if not YTDLP_OK:
            return {"ok": False, "error": "yt-dlp not installed."}

        result = self._fetch_info(query)
        if not result["ok"]:
            return result

        with self._queue_lock:
            self.queue.append(result["track"])

        if not self.is_playing:
            self._start_playback()
            return {"ok": True, "msg": f"Playing: {result['track']['title']}"}
        return {"ok": True, "msg": f"Added to queue: {result['track']['title']}  (#{len(self.queue)})"}

    def play_playlist(self, queries: List[str]) -> Dict[str, Any]:
        """Queue multiple tracks at once."""
        added = 0
        for q in queries:
            r = self._fetch_info(q)
            if r["ok"]:
                with self._queue_lock:
                    self.queue.append(r["track"])
                added += 1
        if added and not self.is_playing:
            self._start_playback()
        return {"ok": True, "msg": f"Queued {added} tracks."}

    # -------------------------------------------------------------- #
    #  CONTROLS                                                        #
    # -------------------------------------------------------------- #
    def pause(self) -> str:
        if self.backend == "vlc" and self._player:
            self._player.pause()
            self.is_paused = True
            return "Paused."
        if self.backend == "mpv" and self._mpv_proc:
            self._mpv_proc.stdin.write(b'cycle pause\n')
            self._mpv_proc.stdin.flush()
            self.is_paused = True
            return "Paused."
        return "Nothing is playing."

    def resume(self) -> str:
        if self.backend == "vlc" and self._player and self.is_paused:
            self._player.pause()   # toggle
            self.is_paused = False
            return "Resumed."
        if self.backend == "mpv" and self._mpv_proc and self.is_paused:
            self._mpv_proc.stdin.write(b'cycle pause\n')
            self._mpv_proc.stdin.flush()
            self.is_paused = False
            return "Resumed."
        return "Nothing is paused."

    def stop(self) -> str:
        with self._queue_lock:
            self.queue.clear()
        self.is_playing = False
        self.current    = None
        if self.backend == "vlc" and self._player:
            self._player.stop()
        elif self.backend == "mpv" and hasattr(self, "_mpv_proc") and self._mpv_proc:
            try:
                self._mpv_proc.terminate()
            except Exception:
                pass
        return "Stopped."

    def next_track(self) -> str:
        self._advance()
        if self.current:
            return f"Skipped.  Now playing: {self.current['title']}"
        return "Queue is empty."

    def set_volume(self, level: int) -> str:
        level = max(0, min(100, level))
        self.volume = level
        if self.backend == "vlc" and self._player:
            self._player.audio_set_volume(level)
        return f"Volume set to {level}%"

    def now_playing(self) -> str:
        if not self.current or not self.is_playing:
            return "Nothing is playing."
        paused = "  [PAUSED]" if self.is_paused else ""
        q_len  = len(self.queue) - 1
        q_str  = f"  ({q_len} more in queue)" if q_len > 0 else ""
        return f"Now playing: {self.current['title']}  [{self.current['duration']}]{paused}{q_str}"

    def list_queue(self) -> str:
        if not self.queue:
            return "Queue is empty."
        lines = [f"Queue ({len(self.queue)} tracks):"]
        for i, t in enumerate(self.queue):
            prefix = "  > " if i == 0 and self.is_playing else f"  {i+1}."
            lines.append(f"{prefix} {t['title']}  [{t['duration']}]")
        return "\n".join(lines)

    def clear_queue(self) -> str:
        with self._queue_lock:
            was = len(self.queue)
            self.queue.clear()
        return f"Cleared {was} tracks from queue."

    # -------------------------------------------------------------- #
    #  INTERNAL                                                        #
    # -------------------------------------------------------------- #
    def _fetch_info(self, query: str) -> Dict[str, Any]:
        """Use yt-dlp to search YouTube and get best audio URL."""
        is_url = query.startswith("http")
        search = query if is_url else f"ytsearch1:{query}"

        ydl_opts = {
            "format"          : "bestaudio/best",
            "quiet"           : True,
            "no_warnings"     : True,
            "extract_flat"    : False,
            "noplaylist"      : True,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(search, download=False)
                if "entries" in info:
                    info = info["entries"][0]

            # find best audio url
            url = None
            if "url" in info:
                url = info["url"]
            elif "formats" in info:
                for f in reversed(info["formats"]):
                    if f.get("acodec") != "none":
                        url = f.get("url")
                        break

            if not url:
                return {"ok": False, "error": "Could not extract audio URL."}

            duration = str(info.get("duration", 0))
            mins     = int(info.get("duration", 0)) // 60
            secs     = int(info.get("duration", 0)) % 60
            dur_str  = f"{mins}:{secs:02d}"

            track = {
                "title"    : info.get("title", query)[:60],
                "url"      : url,
                "webpage"  : info.get("webpage_url", ""),
                "duration" : dur_str,
                "uploader" : info.get("uploader", ""),
                "thumbnail": info.get("thumbnail", ""),
            }
            return {"ok": True, "track": track}

        except Exception as e:
            return {"ok": False, "error": f"yt-dlp error: {e}"}

    def _start_playback(self) -> None:
        """Pull first track from queue and start playing in background."""
        t = threading.Thread(target=self._playback_loop, daemon=True)
        t.start()

    def _playback_loop(self) -> None:
        self.is_playing = True
        while True:
            with self._queue_lock:
                if not self.queue:
                    self.is_playing = False
                    self.current    = None
                    break
                track = self.queue[0]

            self.current   = track
            self.is_paused = False
            print(f"\n{C.INFO}  [MUSIC] Now playing: {track['title']}  [{track['duration']}]{C.RESET}")

            if self.backend == "vlc":
                self._play_vlc(track["url"])
            else:
                self._play_mpv(track["url"])

            with self._queue_lock:
                if self.queue:
                    self.queue.pop(0)

    def _play_vlc(self, url: str) -> None:
        media = self._vlc_instance.media_new(url)
        self._player.set_media(media)
        self._player.play()
        time.sleep(2)
        while True:
            state = self._player.get_state()
            if state in (_vlc.State.Ended, _vlc.State.Error, _vlc.State.Stopped):
                break
            if not self.is_playing:
                self._player.stop()
                break
            time.sleep(1)

    def _play_mpv(self, url: str) -> None:
        try:
            self._mpv_proc = subprocess.Popen(
                ["mpv", "--no-video", "--really-quiet",
                 f"--volume={self.volume}", url],
                stdin=subprocess.PIPE,
            )
            while self._mpv_proc.poll() is None:
                if not self.is_playing:
                    self._mpv_proc.terminate()
                    break
                time.sleep(1)
        except FileNotFoundError:
            print(f"{C.ERR}  mpv not found.  Install from mpv.io{C.RESET}")

    def _advance(self) -> None:
        """Skip current track."""
        if self.backend == "vlc" and self._player:
            self._player.stop()
        elif self.backend == "mpv" and hasattr(self, "_mpv_proc") and self._mpv_proc:
            try:
                self._mpv_proc.terminate()
            except Exception:
                pass

    @staticmethod
    def _mpv_available() -> bool:
        try:
            subprocess.run(["mpv", "--version"], capture_output=True, timeout=3)
            return True
        except Exception:
            return False