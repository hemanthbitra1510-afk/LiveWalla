#!/usr/bin/env python3
"""
NORIS Camera Setup — installs and configures a camera site in one go.

Sign in, fill in the camera, press one button. It installs ffmpeg and IIS if
they are missing, opens the firewall, creates the folder and start script,
registers the camera on the website, and starts streaming in the background.
"Test camera" shows the camera's live picture right inside the window.

"Live view" shows every camera on the account, as the website's Live View
does, so the app can be used from any PC to watch. A camera set up on this PC
plays straight from the camera; any other plays the stream the website plays.

Each camera can also be recorded on this PC for playback, keeping as many days
as you choose. The recorder is a separate ffmpeg that copies the camera's video
to disk without re-encoding, so it never touches the live stream.

Only the Python standard library is used, so the built .exe stays small. The
live preview needs no extra libraries either: ffmpeg decodes the camera and
hands raw frames to tkinter.

Build (or double-click build_exe.bat):
    python -m pip install pyinstaller
    python -m PyInstaller --onefile --windowed --clean --name LiveWalla ^
        --icon noris.ico --version-file version_info.txt noris_setup.py
"""

import os
import re
import sys
import json
import time
import queue
import shutil
import socket
import ctypes
import subprocess
import threading
import ipaddress
import collections
from datetime import datetime, timedelta, timezone
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

# ---------------------------------------------------------------- settings
APP_TITLE    = "Live Walla Setup"
API_BASE     = "https://livewalla.norissolutions.com/backend"
SITE_URL     = "https://livewalla.norissolutions.com"
CREDIT       = "Designed & Developed by Hemanth"
COPYRIGHT    = "© 2026 Noris Solutions Pvt. Ltd. All Rights Reserved."
PRODUCT      = "Live Walla 1.0"
TAGLINE      = "Secure Video Surveillance Platform"
FFMPEG_HELP  = "https://www.gyan.dev/ffmpeg/builds/"
DEFAULT_ROOT = r"D:\LiveStreaming"
IIS_SITE     = "NorisCameraLive"
IIS_PORT     = 8080

# Streaming server, used when a site has no reachable address of its own.
PUSH_HOST    = "stream.norissolutions.com"
PUSH_RTMP    = 1935      # the PC pushes here
PUSH_HLS     = 8888      # viewers watch from here (https)

# ---------------------------------------------------------------- palette
# Warm off-white with navy text and a gold accent, matching the website.
BG      = "#f5f2ec"   # window background
PANEL   = "#ffffff"   # cards
PANEL_2 = "#ebe6dc"   # input wells, log
LINE    = "#e0d9cb"   # borders
GOLD    = "#a8781f"
GOLD_D  = "#8c6317"
CREAM   = "#16263d"   # headings (dark on light)
TEXT    = "#1b2a40"
MUTED   = "#6d7d93"
OK      = "#16794a"
WARN    = "#a86a10"
BAD     = "#c0392b"
VIDEO   = "#16263d"   # preview background, the same navy as the headings
VIDEO_T = "#c3ccd8"   # text shown on the preview background

# ---------------------------------------------------------------- preview
PV_FPS       = 12     # plenty to judge a camera, light on this PC
PV_TICK_MS   = 40     # how often the window looks for a new frame
PV_CONNECT_S = 15     # give up if the first picture takes longer than this
PV_STALL_S   = 8      # treat the picture as lost after this long without a frame
PV_RETRIES   = 5      # reconnect attempts after a picture that was working drops

# ---------------------------------------------------------------- live view
GRID_SIZES   = (1, 4, 9, 16)   # cameras per page, as on the website
GRID_DEFAULT = 9
ALL_SITES    = "All sites"
UNASSIGNED   = "Unassigned"    # cameras with no location, as the website names them

# ---------------------------------------------------------------- playback
# Playback plays either the recordings this PC makes (see "recording" below)
# or straight from the recorder's own disk over RTSP, the same way the
# website's playback works. Either way it decodes on at most PB_THREADS CPU
# threads, so the live stream always keeps the rest of the CPU. (Lowering
# playback's priority instead was tried: next to six live cameras it starved
# and played at half speed.)
PB_FPS       = 12     # also how playback position is counted: frames / PB_FPS
PB_THREADS   = 2      # most CPU threads playback may use
PB_WINDOW_S  = 3600   # ask the recorder for an hour at a time, then carry on
PB_CONNECT_S = 20     # recorders can be slow to find footage
# Hikvision documents its playback times as UTC ("...Z"), but many recorders
# read them as their own local time. Set True if playback starts off by your
# time-zone offset (5 h 30 min in India).
HIK_PLAYBACK_UTC = False

# ---------------------------------------------------------------- recording
# A second ffmpeg per camera, apart from the live one, copies the camera's
# video to disk as it arrives: no re-encoding, so almost no CPU, and stopping
# or changing it never interrupts the live picture. Files are named by the
# time they start, which is all playback needs to find a moment.
#
#   <SAVE TO>\recordings\<stream>\2026-12-02_10-20-00.mkv   one per 10 minutes
#   <SAVE TO>\record_<stream>.bat                           the recorder
#
# Recordings older than the days chosen are deleted every few minutes. If the
# disk still runs low, the oldest go first, so the live stream (which writes
# to the same disk) always has room.
REC_DIR         = "recordings"
REC_KEEP_DAYS   = (0, 1, 2, 3, 7, 15, 30)   # choices offered; 0 = not recorded
REC_DEFAULT     = 1
REC_SEGMENT_S   = 600     # a new file every 10 minutes, on the clock
REC_CLEAN_S     = 600     # how often old recordings are cleared out
REC_MIN_FREE_GB = 5       # below this free space, delete the oldest first
REC_LAG_S       = 30      # the newest seconds may not be on disk yet
REC_ACTIVE_S    = 90      # a file written this recently means "recording"

F_H1   = ("Segoe UI Semibold", 17)
F_H2   = ("Segoe UI Semibold", 11)
F_BODY = ("Segoe UI", 10)
F_SM   = ("Segoe UI", 9)
F_LBL  = ("Segoe UI Semibold", 8)
F_MONO = ("Consolas", 9)

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


# =========================================================== small helpers
def run(cmd, timeout=900):
    """Run a command; return (returncode, combined output). Never raises."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout, creationflags=NO_WINDOW)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, str(e)


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def api(method, path, payload=None, token=None, timeout=30):
    """Minimal JSON client. Returns (status, dict)."""
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API_BASE + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {"message": f"Server error ({e.code})"}
    except urllib.error.URLError as e:
        return 0, {"message": f"Cannot reach the server: {e.reason}"}
    except Exception as e:
        return 0, {"message": str(e)}


def website_problem(st, resp):
    """A failed website request in plain English: (reason, what to do)."""
    msg = (resp or {}).get("message") or f"Server error ({st})"
    if st == 0:
        return msg, "Check this PC's internet connection, then try again."
    if st == 401:
        return "Your sign-in has expired.", "Sign out, sign in again, then try again."
    if st == 403:
        return msg, "Your account isn't allowed to do this. Ask your company's Owner."
    if "unknown column" in msg.lower():
        return msg, ("The website's database is missing an update. Run "
                     "backend/database/migration_stream_host.sql on it once, then try again.")
    return msg, "Please try again."


def find_ffmpeg():
    for c in ("ffmpeg", r"C:\ffmpeg\bin\ffmpeg.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe")):
        rc, _ = run([c, "-version"], timeout=15)
        if rc == 0:
            return c
    return None


def refresh_path():
    """Reload PATH from the registry so a just-installed tool is visible."""
    try:
        import winreg
        parts = []
        for hive, sub in (
            (winreg.HKEY_LOCAL_MACHINE,
             r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
            (winreg.HKEY_CURRENT_USER, "Environment"),
        ):
            try:
                k = winreg.OpenKey(hive, sub)
                val, _ = winreg.QueryValueEx(k, "Path")
                parts.append(val)
                winreg.CloseKey(k)
            except OSError:
                pass
        if parts:
            os.environ["PATH"] = os.pathsep.join(parts) + os.pathsep + os.environ.get("PATH", "")
    except Exception:
        pass


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def detect_connection():
    """
    Work out whether this site can be reached from outside.

    The giveaway is the second hop out of the network. A normal public address
    means the connection is ours and a port can be forwarded to this PC. A
    10.x or 100.64–100.127 address means the provider shares one address among
    many customers, so nothing outside can reach us and the stream has to be
    pushed out instead.

    Returns "local", "push", or "unknown".
    """
    rc, out = run(["tracert", "-h", "2", "-w", "900", "-d", "8.8.8.8"], timeout=45)
    hops = re.findall(r"^\s*(\d+)\s+.*?(\d+\.\d+\.\d+\.\d+)\s*$",
                      out, re.M)
    for num, ip in hops:
        if num != "2":
            continue
        a, b = (int(x) for x in ip.split(".")[:2])
        if a == 10 or (a == 100 and 64 <= b <= 127) or (a == 172 and 16 <= b <= 31):
            return "push"
        if a == 192 and b == 168:
            return "unknown"      # still inside a private network
        return "local"
    return "unknown"


def rtsp_url(brand, ip, user, pwd, channel, stream):
    from urllib.parse import quote
    u, p = quote(user, safe=""), quote(pwd, safe="")
    base = f"rtsp://{u}:{p}@{ip}:554"
    sub = 1 if stream == "sub" else 0
    if brand == "hikvision":
        return f"{base}/Streaming/Channels/{channel}{'02' if sub else '01'}"
    if brand == "uniview":
        return f"{base}/media/video{channel}"
    if brand == "generic":
        return f"{base}/stream{sub + 1}"
    return f"{base}/cam/realmonitor?channel={channel}&subtype={sub}"


def camera_problem(out):
    """Turn ffmpeg's complaint into (short status, plain-English message)."""
    if "401" in out:
        return "Wrong password", "Wrong username or password."
    if "404" in out:
        return "Wrong channel", "That channel doesn't exist. Try another number."
    return "No response", "No video. Check the IP and that the camera is on."


def is_lan_host(host):
    """True for an address that only works inside one network (192.168.x …)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False                          # a name, e.g. stream.example.com
    return ip.is_private or ip.is_loopback or ip.is_link_local


def stream_problem(out, url):
    """Why a website stream (HLS) gave no picture: (short status, message).

    Unlike a camera login, asking such a stream again harms nothing, so the
    caller keeps retrying whatever this says.
    """
    low = out.lower()
    if re.search(r"\b404\b", out):
        return "Not streaming", ("No live video for this camera right now.\n"
                                 "Check that its site PC is on and streaming.")
    if re.search(r"\b40[13]\b", out):
        return "Refused", "The streaming server refused this camera's video."
    host = urlsplit(url).hostname or ""
    if is_lan_host(host):
        return "LAN only", (f"This camera's video is at {host}, an address\n"
                                     "on its site's own network. It plays only there.")
    if any(k in low for k in ("refused", "timed out", "unreachable", "no route",
                              "resolve", "error number -138", "i/o error")):
        return "Can't reach", ("Can't reach this camera's stream.\n"
                               "Check this PC's internet connection.")
    return "Unavailable", ("Stream unavailable.\n"
                           "Check that the camera is streaming from its site PC.")


class PreviewSession:
    """One ffmpeg process feeding frames to the live preview."""

    def __init__(self, proc, url, w, h):
        self.proc, self.url, self.w, self.h = proc, url, w, h
        self.frame = None        # newest frame as PPM bytes; older ones are dropped
        self.frames = 0          # frames shown so far
        self.decoded = 0         # frames ffmpeg delivered, shown or dropped: the
                                 # true clock, since painting can skip some
        self.info = None         # (codec, "1920x1080") read from ffmpeg's report
        self.tail = collections.deque(maxlen=40)   # ffmpeg's last words, for errors
        self.ended = False       # ffmpeg has exited
        self.reconnect = False   # started again after a working picture dropped
        self.started = time.monotonic()
        self.last = self.started  # when the newest frame arrived

    def read_frames(self, report):
        """Background thread: raw RGB from ffmpeg, wrapped as PPM for tkinter."""
        size = self.w * self.h * 3
        head = f"P6\n{self.w} {self.h}\n255\n".encode()
        try:
            while True:
                buf = self.proc.stdout.read(size)
                if not buf or len(buf) < size:
                    break
                self.frame = head + buf
                self.decoded += 1
                self.last = time.monotonic()
        except (OSError, ValueError):
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass
        report.join(timeout=2)   # so the reason it stopped has been read
        self.ended = True

    def read_report(self):
        """Background thread: keep ffmpeg's messages and spot the camera format."""
        try:
            for raw in self.proc.stderr:
                line = raw.decode("utf-8", "replace").rstrip()
                self.tail.append(line)
                if self.info is None:
                    m = re.search(r"Video:\s*(\w+).*?(\d{3,4}x\d{3,4})", line)
                    if m:
                        self.info = (m.group(1).lower(), m.group(2))
        except (OSError, ValueError):
            pass

    def kill(self):
        try:
            self.proc.kill()
        except Exception:
            pass


def open_preview(ffmpeg, url, w, h, fps=PV_FPS, realtime=False, seek=None,
                 threads=None):
    """Start ffmpeg decoding a camera into w×h frames; returns a PreviewSession.

    Frames come out at exactly the size asked for, letterboxed in the panel
    colour, so tkinter only has to paint them. `realtime` paces reading at
    normal speed, for recordings a recorder might send faster than that.
    `url` may also be a recording on this PC, started `seek` seconds in.
    `threads` caps the CPU threads decoding uses, leaving the rest to the
    live stream. Raises OSError if ffmpeg cannot be started.
    """
    vf = (f"fps={fps},"
          f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=bilinear,"
          f"format=rgb24,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x{VIDEO[1:]}")
    # ffmpeg refuses RTSP options for a file, so only a camera gets them.
    rtsp = ["-rtsp_transport", "tcp"] if url.lower().startswith("rtsp://") else []
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-nostats",
           *rtsp, "-fflags", "nobuffer", "-flags", "low_delay",
           *(["-re"] if realtime else []),
           # Even -ss 0 helps: with -re, a file shows its first picture in
           # about 0.2 s instead of 1.5 s.
           *(["-ss", f"{seek:.3f}"] if seek is not None else []),
           *(["-threads", str(threads)] if threads else []),
           "-i", url,
           "-map", "0:v:0", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=NO_WINDOW)
    s = PreviewSession(proc, url, w, h)
    report = threading.Thread(target=s.read_report, daemon=True)
    report.start()
    threading.Thread(target=s.read_frames, args=(report,), daemon=True).start()
    return s


def sub_stream_url(url):
    """The same camera's lighter sub stream, when the address shows how; else None."""
    for pat, rep in ((r"([?&]subtype=)0\b", r"\g<1>1"),                 # Dahua, CP Plus…
                     (r"(/Streaming/Channels/\d+?)01$", r"\g<1>02"),    # Hikvision
                     (r"/stream1$", "/stream2")):                       # generic
        new, n = re.subn(pat, rep, url)
        if n:
            return new
    return None


def playback_url(live_url, start, end):
    """The recorder's playback address for `start`..`end`, or None if unknown.

    Built from the camera's live address, so it uses the same recorder,
    channel, login and quality. Times are the recorder's own clock, taken to
    be this PC's local time. This is also what a "save this clip" feature
    needs:  ffmpeg -rtsp_transport tcp -i <url> -c copy clip.mp4
    """
    m = re.match(r"(rtsp://[^/]+)(/.*)$", live_url)
    if not m:
        return None
    base, path = m.groups()

    # Dahua, CP Plus, Secureye:  starttime=2026_12_01_10_15_00
    d = re.match(r"/cam/realmonitor\?channel=(\d+)&subtype=(\d+)", path)
    if d:
        f = "%Y_%m_%d_%H_%M_%S"
        return (f"{base}/cam/playback?channel={d[1]}&subtype={d[2]}"
                f"&starttime={start:{f}}&endtime={end:{f}}")

    # Hikvision: live /Streaming/Channels/101 -> recorded /Streaming/tracks/101
    h = re.match(r"/Streaming/Channels/(\d+)$", path)
    if h:
        if HIK_PLAYBACK_UTC:
            start, end = (datetime.fromtimestamp(t.timestamp(), timezone.utc)
                          for t in (start, end))
        f = "%Y%m%dT%H%M%SZ"
        return f"{base}/Streaming/tracks/{h[1]}?starttime={start:{f}}&endtime={end:{f}}"

    # Uniview: c<channel>/b<start>/e<end>/replay, as Unix times
    u = re.match(r"/media/video(\d+)$", path)
    if u:
        return f"{base}/c{u[1]}/b{int(start.timestamp())}/e{int(end.timestamp())}/replay/"

    return None                                   # generic cameras: no standard


def find_local_cameras(root):
    """Cameras set up on this PC, read back from the start scripts in `root`."""
    cams = []
    try:
        names = os.listdir(root)
    except OSError:
        return cams
    for fn in names:
        m = re.fullmatch(r"start_(.+)\.bat", fn, re.I)
        if not m:
            continue
        try:
            # Same encoding the script was written with.
            with open(os.path.join(root, fn), errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        u = re.search(r'-i\s+"(rtsp://[^"]+)"', text)
        if not u:
            continue
        url = u.group(1).replace("%%", "%")      # undo the .bat escaping
        t = re.search(r"^title\s+NORIS\s+-\s+(.+?)\s*$", text, re.M)
        cams.append({"stream": m.group(1), "name": t.group(1) if t else m.group(1),
                     "location": "", "url": url, "sub_url": sub_stream_url(url)})
    # cam2 before cam10
    cams.sort(key=lambda c: [int(p) if p.isdigit() else p.lower()
                             for p in re.split(r"(\d+)", c["stream"])])
    return cams


# ============================================================ recording
REC_NAME = re.compile(r"(\d{4})-(\d\d)-(\d\d)_(\d\d)-(\d\d)-(\d\d)\.mkv", re.I)


def keep_label(days):
    """How a number of days to keep is shown: "Off", "1 day", "7 days"."""
    return "Off" if not days else f"{days} day{'' if days == 1 else 's'}"


def keep_days_of(label):
    m = re.match(r"\s*(\d+)", label or "")
    return int(m.group(1)) if m else 0


def rec_folder(root, stream):
    return os.path.join(root, REC_DIR, stream)


def rec_script(root, stream):
    return os.path.join(root, f"record_{stream}.bat")


def read_keep_days(root, stream):
    """Days this camera's recordings are kept, read from its recorder; 0 if none."""
    try:
        with open(rec_script(root, stream), errors="replace") as fh:
            m = re.search(r'^set "KEEP_DAYS=(\d+)"', fh.read(), re.M)
    except OSError:
        return 0
    return int(m.group(1)) if m else 0


def list_recordings(folder):
    """A camera's recordings, oldest first, as (start, end, path, bytes).

    The start comes from the file name. The end is when the file was last
    written, which for the newest one is about now while it is recording.
    """
    found = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return found
    for e in entries:
        m = REC_NAME.fullmatch(e.name)
        if not m:
            continue
        try:
            st = e.stat()
            found.append([datetime(*map(int, m.groups())), st.st_mtime, e.path, st.st_size])
        except (ValueError, OSError):
            continue
    found.sort(key=lambda f: f[0])
    if found:
        # The folder's own listing lags for a file still being written.
        try:
            st = os.stat(found[-1][2])
            found[-1][1], found[-1][3] = st.st_mtime, st.st_size
        except OSError:
            pass
    return [(s, max(s, datetime.fromtimestamp(t)), p, n) for s, t, p, n in found]


def pick_recording(files, when):
    """Where to play `when` from: (index into files, seconds into that file).

    In a gap between recordings, or before the first, playback starts at the
    next recording. None if nothing was recorded after `when`.
    """
    for i, (start, end, _path, _size) in enumerate(files):
        if when < end - timedelta(seconds=1):
            return i, max(0.0, (when - start).total_seconds())
    return None


def recording_summary(folder):
    files = list_recordings(folder)
    newest = files[-1][1] if files else None
    return {"count": len(files),
            "bytes": sum(f[3] for f in files),
            "oldest": files[0][0] if files else None,
            "newest": newest,
            "active": bool(newest) and
                      (datetime.now() - newest).total_seconds() < REC_ACTIVE_S}


def fmt_size(n):
    for unit, size in (("TB", 1 << 40), ("GB", 1 << 30), ("MB", 1 << 20)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{n // 1024} KB"


def ffmpeg_major(ffmpeg):
    """ffmpeg's major version; None for builds named by date, which are recent."""
    _rc, out = run([ffmpeg, "-version"], timeout=15)
    m = re.search(r"ffmpeg version n?(\d+)\.", out)
    return int(m.group(1)) if m else None


def ffmpeg_bat_lines(ffmpeg):
    """.bat lines that set %FFMPEG% to ffmpeg's full path, so a script finds
    it even at boot or from a process started before ffmpeg was installed,
    when PATH does not have it. A winget install keeps it in a folder named
    by version, which an update replaces: then look for the newest one
    beside it, and failing that, ask PATH."""
    ffmpeg = shutil.which(ffmpeg) or ffmpeg
    pct = lambda s: s.replace("%", "%%")      # "%" is special in a .bat
    lines = [f'set "FFMPEG={pct(ffmpeg)}"']
    versioned = os.path.dirname(os.path.dirname(ffmpeg))       # …\ffmpeg-8.1-x
    if os.path.basename(versioned).lower().startswith("ffmpeg-"):
        pkg = pct(os.path.dirname(versioned))
        lines.append(f'if not exist "%FFMPEG%" for /d %%D in ("{pkg}\\ffmpeg-*") do '
                     f'if exist "%%D\\bin\\ffmpeg.exe" set "FFMPEG=%%D\\bin\\ffmpeg.exe"')
    lines.append('if not exist "%FFMPEG%" set "FFMPEG=ffmpeg"')
    return lines


def recorder_script(ffmpeg, url, root, stream, cam_name, days, old_ffmpeg=False):
    """The text of record_<stream>.bat.

    Two loops in one script: ffmpeg copying the camera into 10-minute files
    (restarted if it stops), and a clean-up every few minutes that deletes
    recordings older than `days` and, if the disk is still low, the oldest.
    The clean-up reads KEEP_DAYS and REC from the environment, so neither
    needs quoting for PowerShell.
    """
    folder = rec_folder(root, stream)
    logs = os.path.join(root, "logs")
    logfile = os.path.join(logs, f"{stream}_rec.log")
    pct = lambda s: s.replace("%", "%%")      # "%" is special in a .bat
    name = re.sub(r'[&|<>^%"]', "", cam_name)   # safe on a "title" line
    # -c copy:   the camera's own video, untouched: no CPU, no quality loss.
    # -timeout:  give up on a camera that stops answering, so the loop
    #            reconnects instead of waiting for ever (-stimeout before 5.0).
    # -segment_atclocktime: files start on the clock, at :00, :10, :20 …
    args = (f'-hide_banner -nostats -loglevel warning '
            f'-rtsp_transport tcp {"-stimeout" if old_ffmpeg else "-timeout"} 15000000 '
            f'-fflags +genpts -i "{url}" -map 0:v:0 -c copy -an '
            f'-f segment -segment_time {REC_SEGMENT_S} -segment_atclocktime 1 '
            f'-reset_timestamps 1 -strftime 1 "{folder}\\%Y-%m-%d_%H-%M-%S.mkv"')
    clean =("$d = $env:REC; "
             "$cut = (Get-Date).AddDays(0 - [int]$env:KEEP_DAYS); "
             "Get-ChildItem -LiteralPath $d -Filter *.mkv | "
             "Where-Object { $_.LastWriteTime -lt $cut } | "
             "Remove-Item -Force -ErrorAction SilentlyContinue; "
             "$f = @(Get-ChildItem -LiteralPath $d -Filter *.mkv | Sort-Object Name); "
             "$i = 0; "
             "while ($i -lt $f.Count - 1 -and "
             f"(New-Object IO.DriveInfo $d).AvailableFreeSpace -lt {REC_MIN_FREE_GB}GB) "
             "{ Remove-Item -LiteralPath $f[$i].FullName -Force "
             "-ErrorAction SilentlyContinue; $i++ }")
    lines = [
        "@echo off",
        f"rem Live Walla - records {name} on this PC, for playback.",
        "rem It runs apart from the live stream and never touches it.",
        "rem Recordings older than KEEP_DAYS days are deleted. Change it in",
        "rem Live Walla (Playback tab), or here and restart this script.",
        f'set "KEEP_DAYS={days}"',
        f'set "REC={pct(folder)}"',
        'if "%~1"=="cleanup" goto cleanup',
        f"title NORIS REC - {name}",
        *ffmpeg_bat_lines(ffmpeg),
        'if not exist "%REC%" mkdir "%REC%"',
        f'if not exist "{pct(logs)}" mkdir "{pct(logs)}"',
        'start "" /b cmd /c ""%~f0" cleanup"',
        ":loop",
        f'echo [%date% %time%] recording {stream} > "{pct(logfile)}"',
        f'"%FFMPEG%" {pct(args)} >> "{pct(logfile)}" 2>&1',
        f'echo [%date% %time%] stopped - retrying in 5s >> "{pct(logfile)}"',
        "timeout /t 5 /nobreak >nul",
        "goto loop",
        "",
        ":cleanup",
        f'powershell -NoProfile -NonInteractive -Command "{clean}" >nul 2>&1',
        f"timeout /t {REC_CLEAN_S} /nobreak >nul",
        "goto cleanup",
    ]
    return "\r\n".join(lines) + "\r\n"


def stop_recorder(stream):
    """End a camera's recorder (its script, the clean-up loop and ffmpeg),
    however it was started. The live stream is a different process and is
    left alone. One started at boot needs administrator rights to stop."""
    ps = (f"$bat = '*record_{stream}.bat*'; $dir = '*\\{REC_DIR}\\{stream}\\*'; "
          "Get-CimInstance Win32_Process | Where-Object { "
          "($_.Name -eq 'cmd.exe' -and $_.CommandLine -like $bat) -or "
          "($_.Name -eq 'ffmpeg.exe' -and $_.CommandLine -like $dir) } | "
          "ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }")
    run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=60)
    time.sleep(1)                             # let go of the file being written


# ================================================================ widgets
class Btn(tk.Frame):
    """Flat button with a hover state — tkinter's own looks dated."""

    KINDS = {
        "primary": (GOLD, "#ffffff", GOLD_D),
        "ghost":   (PANEL, TEXT, "#f0ece3"),
        "quiet":   (BG, MUTED, "#ece7dd"),
    }

    def __init__(self, parent, text, command, kind="ghost", width=None, small=False, **kw):
        self.bg, self.fg, self.hover = self.KINDS[kind]
        super().__init__(parent, bg=self.bg, highlightthickness=0, **kw)
        self.command = command
        self.enabled = True
        self.lbl = tk.Label(self, text=text, bg=self.bg, fg=self.fg,
                            font=("Segoe UI Semibold", 10), cursor="hand2",
                            padx=11 if small else 18, pady=4 if small else 9)
        if width:
            self.lbl.configure(width=width)
        self.lbl.pack()
        for w in (self, self.lbl):
            w.bind("<Enter>", self._on)
            w.bind("<Leave>", self._off)
            w.bind("<Button-1>", self._click)

    def _on(self, _e=None):
        if self.enabled:
            self.configure(bg=self.hover)
            self.lbl.configure(bg=self.hover)

    def _off(self, _e=None):
        self.configure(bg=self.bg)
        self.lbl.configure(bg=self.bg)

    def _click(self, _e=None):
        if self.enabled and self.command:
            self.command()

    def set_text(self, t):
        self.lbl.configure(text=t)

    def set_enabled(self, on):
        self.enabled = on
        self.lbl.configure(fg=self.fg if on else MUTED,
                           cursor="hand2" if on else "arrow")

    def set_kind(self, kind):
        """Restyle, e.g. to mark the chosen one of a row of buttons."""
        self.bg, self.fg, self.hover = self.KINDS[kind]
        self.configure(bg=self.bg)
        self.lbl.configure(bg=self.bg, fg=self.fg if self.enabled else MUTED)


def card(parent, **kw):
    return tk.Frame(parent, bg=PANEL, highlightthickness=1,
                    highlightbackground=LINE, **kw)


def entry(parent, value="", show=None, width=26):
    e = tk.Entry(parent, width=width, show=show, bg=PANEL_2, fg=TEXT,
                 insertbackground=GOLD, relief="flat", font=F_BODY,
                 highlightthickness=1, highlightbackground=LINE,
                 highlightcolor=GOLD, disabledbackground=BG,
                 disabledforeground=MUTED)
    if value:
        e.insert(0, value)
    return e


class PreviewTile(tk.Frame):
    """One camera on the Live view tab: its name, its state and the live picture.

    A camera set up on this PC (kind "rtsp") plays straight from the camera.
    Any other (kind "hls") plays the stream the website plays, paced at
    normal speed, since a website stream arrives in bursts of a few seconds.

    Looks after itself: falls back from the light sub stream to the main one
    when a camera has no sub stream, and keeps retrying a camera that is off.
    A wrong camera password is never retried, since repeated failed logins
    can lock the camera's account (and with it the stream to the website).
    A website stream is always retried: asking again harms nothing.
    """

    HEAD = 26   # height of the name strip above the picture

    def __init__(self, parent, app, cam, w, h, fps, prefer_sub, on_open, subtitle=""):
        super().__init__(parent, bg=PANEL, highlightthickness=1,
                         highlightbackground=LINE)
        self.app, self.w, self.h, self.fps = app, w, h, fps
        self.hls = cam.get("kind") == "hls"
        self.key = cam["url"]     # identifies the camera in app.grid_failed
        self.urls = ([cam["sub_url"], cam["url"]] if prefer_sub and cam["sub_url"]
                     else [cam["url"]])
        self.ui = 0               # which of self.urls is in use
        self.url_ok = False       # the current url has delivered a picture
        self.s = None
        self.running = False
        self.live = False         # picture on screen right now
        self.shown = False        # the picture, not a message, is showing
        # Pending timers. They are cancelled in stop(): a timer still pending
        # when its tile is destroyed can end up calling a new tile's callback.
        self.retry_job = None
        self.tick_job = None

        head = tk.Frame(self, bg=PANEL, height=self.HEAD)
        head.pack(fill="x")
        head.pack_propagate(False)
        self.badge = tk.Label(head, text="", bg=PANEL, fg=MUTED, font=F_LBL)
        self.badge.pack(side="right", padx=8)
        name = tk.Label(head, text=cam["name"], bg=PANEL, fg=CREAM,
                        font=("Segoe UI Semibold", 9), anchor="w")
        name.pack(side="left", padx=(8, 4))
        self.name_lbl = name
        parts = [self, head, name, self.badge]
        # The site's name, shown only while it fits whole: see _fit_head.
        self.where = None
        if subtitle:
            self.where = tk.Label(head, text=subtitle, bg=PANEL, fg=MUTED,
                                  font=("Segoe UI", 8), anchor="w")
            parts.append(self.where)
            self._fit_head()

        box = tk.Frame(self, bg=VIDEO, width=w, height=h)
        box.pack()
        box.pack_propagate(False)
        self.view = tk.Label(box, bg=VIDEO, fg=VIDEO_T, font=F_SM, bd=0,
                             padx=0, pady=0, justify="center",
                             wraplength=max(120, w - 24))
        self.view.place(relx=.5, rely=.5, anchor="center")
        self.img = tk.PhotoImage(width=w, height=h)

        for wd in (*parts, box, self.view):
            wd.bind("<Double-Button-1>", lambda _e: on_open(cam))
        self._text("Waiting…")

    def start(self):
        if not self.key:
            self._badge("NOT SET UP", MUTED)
            self._text("Not configured.\nThis camera has no stream address yet.")
            return
        failed = self.app.grid_failed.get(self.key)
        if failed:
            # Already refused this session (e.g. wrong password). Tiles are
            # rebuilt on every resize, so asking again each time could add up
            # to enough failed logins to lock the camera. "Refresh" retries.
            self._badge(failed[0].upper(), BAD)
            self._text(f"{failed[1]}\nPress “Refresh” to try again.")
            return
        if not self.running:
            self.running = True
            self._open()

    def stop(self):
        self.running = False
        for job in (self.retry_job, self.tick_job):
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self.retry_job = self.tick_job = None
        s, self.s = self.s, None
        if s:
            s.kill()

    def _open(self):
        self.retry_job = None
        if not self.running:
            return
        if not self.app.ffmpeg:
            self._badge("NO FFMPEG", BAD)
            self._text("ffmpeg is missing.\nInstall it on the “Add camera” tab.")
            return
        try:
            s = open_preview(self.app.ffmpeg, self.urls[self.ui], self.w, self.h, self.fps,
                             realtime=self.hls)
        except OSError as e:
            self._badge("ERROR", BAD)
            self._text(f"Could not start the preview:\n{e}")
            return
        self.s = s
        self._badge("CONNECTING…", GOLD)
        if not self.shown:
            self._text("Connecting…")
        self.tick_job = self.after(PV_TICK_MS, lambda: self._tick(s))

    def _tick(self, s):
        self.tick_job = None
        if self.s is not s:
            return                            # stopped, or replaced
        frame, s.frame = s.frame, None
        if frame:
            try:
                self.img.configure(data=frame, format="PPM")
            except tk.TclError:
                return                        # tile closed
            s.frames += 1
            if s.frames == 1:
                self.live = self.shown = self.url_ok = True
                self.view.configure(image=self.img, text="")
                self._badge("● LIVE", OK)

        now = time.monotonic()
        if (s.ended
                or (s.frames == 0 and now - s.started > PV_CONNECT_S)
                or (s.frames and now - s.last > PV_STALL_S)):
            self._lost(s)
            return
        self.tick_job = self.after(PV_TICK_MS, lambda: self._tick(s))

    def _lost(self, s):
        s.kill()
        self.s = None
        self.live = False
        out = "\n".join(s.tail)
        if (s.frames == 0 and not self.url_ok and "401" not in out
                and self.ui + 1 < len(self.urls)):
            self.ui += 1                      # no usable sub stream: use the main one
            self._open()
            return
        if s.frames:                          # was working: reconnect, keep last frame
            self._badge("RECONNECTING…", WARN)
            self.retry_job = self.after(3000, self._open)
            return
        if self.hls:                          # a website stream: just try again later
            short, msg = stream_problem(out, s.url)
            self._badge(short.upper(), BAD)
            self._text(f"{msg}\nTrying again…")
            self.retry_job = self.after(10000, self._open)
            return
        short, msg = camera_problem(out)
        self._badge(short.upper(), BAD)
        if "401" in out or "404" in out:      # will not fix itself; never hammer it
            self.running = False
            self.app.grid_failed[self.key] = (short, msg)
            self._text(msg)
            return
        self._text(f"{msg}\nTrying again…")
        self.retry_job = self.after(10000, self._open)

    def _text(self, text):
        self.shown = False
        self.view.configure(image="", text=text)

    def _badge(self, text, color):
        self.badge.configure(text=text, fg=color)
        self._fit_head()

    def _fit_head(self):
        """Show the site's name beside the camera's only if all of it fits
        next to the badge: a name cut to a letter or two reads as noise."""
        if self.where is None:
            return
        room = (self.w - self.name_lbl.winfo_reqwidth() - 12
                - self.badge.winfo_reqwidth() - 16)
        packed = bool(self.where.winfo_manager())
        if self.where.winfo_reqwidth() <= room:
            if not packed:
                self.where.pack(side="left")
        elif packed:
            self.where.pack_forget()


# ==================================================================== app
class SetupApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        # Taller when the screen allows, so the live preview and the activity
        # log both have room. Never below 680: the form needs that height.
        h = max(680, min(760, self.winfo_screenheight() - 90))
        self.geometry(f"1020x{h}")
        self.minsize(940, 620)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.token = None
        self.refresh_tok = None   # renews self.token, which lasts only 15 minutes
        self.auth_lock = threading.Lock()
        self.user = {}
        self.dvrs = []
        self.added = []
        self.last_dvr_id = None
        self.last_channel = 0
        self.ffmpeg = None
        self.codec = None
        self.busy = False
        self.log_q = queue.Queue()
        self.logbox = None
        self.status_lbl = None
        self.pv = None            # the running PreviewSession, if any
        self.pv_img = None
        self.pv_box = None
        self.pv_retries = 0
        self.tab = "add"          # "add", "preview" (Live view) or "playback"
        self.grid_tiles = []      # PreviewTiles on the Live view tab
        self.grid_gen = 0         # bumped to cancel pending tile starts
        self.grid_cams = []       # every camera found, before the SITE filter
        self.grid_loading = False
        self.grid_focus = None    # the one camera shown large, if any
        self.grid_size = None
        self.grid_job = None
        self.grid_area = None
        self.grid_page = 0
        self.grid_per_page = GRID_DEFAULT
        self.grid_range = (0, 0, 0)   # first shown, how many shown, how many in all
        self.grid_failed = {}     # camera url -> (short, message): don't ask again
        self.cams_gen = 0         # bumped to drop camera-list answers no longer wanted
        self.pb_s = None          # the running playback (a PreviewSession)
        self.pb_box = None
        self.pb_img = None
        self.pb_cams = []         # cameras offered on the Playback tab
        self.pb_labels = []       # their names, as shown in the list
        self.pb_paused_at = None  # where a paused playback will resume

        self._theme()
        self.screen_login()
        self.after(100, self._drain)

    def stop_all_video(self):
        """Never leave a preview or playback ffmpeg behind."""
        self._pv_kill()
        self._grid_stop()
        self._pb_kill()

    def _on_close(self):
        self.stop_all_video()
        self.destroy()

    def _theme(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("N.TCombobox", fieldbackground=PANEL_2, background=PANEL,
                    foreground=TEXT, arrowcolor=GOLD, bordercolor=LINE,
                    lightcolor=PANEL_2, darkcolor=PANEL_2, borderwidth=1)
        s.map("N.TCombobox", fieldbackground=[("readonly", PANEL_2)],
              foreground=[("readonly", TEXT)])

    def _clear(self):
        self.stop_all_video()
        self.pv_box = None
        self.grid_area = None
        self.pb_box = None
        for w in self.winfo_children():
            w.destroy()

    # ------------------------------------------------------------- logging
    def log(self, msg, kind="info"):
        self.log_q.put((str(msg), kind))

    def _drain(self):
        try:
            while True:
                msg, kind = self.log_q.get_nowait()
                if self.logbox:
                    self.logbox.configure(state="normal")
                    self.logbox.insert("end", msg + "\n", kind)
                    self.logbox.see("end")
                    self.logbox.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def status(self, text, color=MUTED):
        if self.status_lbl:
            self.status_lbl.configure(text=text, fg=color)

    # ------------------------------------------------------------- website
    def _api(self, method, path, payload=None, timeout=30):
        """api() as the signed-in user. The access token lasts 15 minutes, so
        when the website says it has run out, renew it once and ask again,
        as the website itself does. Safe to call from any thread."""
        token = self.token
        st, resp = api(method, path, payload, token, timeout)
        if st != 401 or not token:
            return st, resp
        with self.auth_lock:
            if self.token == token:           # not already renewed by another call
                rt = self.refresh_tok
                if not rt:
                    return st, resp
                st2, r2 = api("POST", "/refresh", {"refresh_token": rt})
                data = r2.get("data") or {}
                if st2 != 200 or not data.get("access_token") or self.token != token:
                    return st, resp           # expired, or signed out meanwhile
                self.token = data["access_token"]
                self.refresh_tok = data.get("refresh_token") or rt
            token = self.token
        if not token:
            return st, resp
        return api(method, path, payload, token, timeout)

    # =============================================== screen 1 — sign in
    def screen_login(self):
        self._clear()
        self.logbox = None
        self.status_lbl = None

        wrap = tk.Frame(self, bg=BG)
        wrap.place(relx=.5, rely=.5, anchor="center")

        tk.Label(wrap, text="NORIS", bg=BG, fg=CREAM,
                 font=("Segoe UI Light", 30)).pack()
        tk.Label(wrap, text="LIVE WALLA", bg=BG, fg=GOLD,
                 font=("Segoe UI Semibold", 11)).pack(pady=(0, 3))
        tk.Label(wrap, text=TAGLINE.upper(), bg=BG, fg=MUTED,
                 font=("Segoe UI", 8)).pack(pady=(0, 16))
        tk.Label(wrap, text="Sign in with your Live Walla account",
                 bg=BG, fg=MUTED, font=F_SM).pack(pady=(0, 20))

        # One column, fixed width, everything flush to the same edges.
        box = card(wrap)
        box.pack()
        form = tk.Frame(box, bg=PANEL)
        form.pack(padx=26, pady=24)
        form.columnconfigure(0, minsize=280)

        tk.Label(form, text="EMAIL", bg=PANEL, fg=GOLD, font=F_LBL).grid(
            row=0, column=0, sticky="w", pady=(0, 4))
        self.in_email = entry(form)
        self.in_email.grid(row=1, column=0, sticky="ew", ipady=6)

        tk.Label(form, text="PASSWORD", bg=PANEL, fg=GOLD, font=F_LBL).grid(
            row=2, column=0, sticky="w", pady=(16, 4))
        self.in_pass = entry(form, show="•")
        self.in_pass.grid(row=3, column=0, sticky="ew", ipady=6)
        self.in_pass.bind("<Return>", lambda _e: self.do_login())

        self.login_msg = tk.Label(form, text="", bg=PANEL, fg=BAD, font=F_SM,
                                  wraplength=280, justify="left", anchor="w")
        self.login_msg.grid(row=4, column=0, sticky="ew", pady=(12, 0))

        self.btn_login = Btn(form, "Sign in", self.do_login, kind="primary")
        self.btn_login.grid(row=5, column=0, sticky="ew", pady=(18, 0))

        if not is_admin():
            tk.Label(wrap,
                     text="Tip · right-click the app and choose “Run as administrator”\n"
                          "so it can install what's missing",
                     bg=BG, fg=WARN, font=F_SM, justify="center").pack(pady=(18, 0))

        # Footer: attribution left, product centre, copyright right.
        foot = tk.Frame(self, bg=PANEL, height=34)
        foot.pack(side="bottom", fill="x")
        foot.pack_propagate(False)
        tk.Frame(foot, bg=LINE, height=1).place(relx=0, rely=0, relwidth=1)

        tk.Label(foot, text=CREDIT, bg=PANEL, fg=GOLD,
                 font=("Segoe UI Semibold", 8)).place(x=18, rely=.5, anchor="w")
        tk.Label(foot, text=PRODUCT, bg=PANEL, fg=CREAM,
                 font=("Segoe UI Semibold", 8)).place(relx=.5, rely=.5, anchor="center")
        tk.Label(foot, text=COPYRIGHT, bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8)).place(relx=1, x=-18, rely=.5, anchor="e")

        self.in_email.focus_set()

    def do_login(self):
        email = self.in_email.get().strip().lower()
        pwd = self.in_pass.get()
        if not email or not pwd:
            self.login_msg.configure(text="Please enter your email and password.")
            return
        self.btn_login.set_text("Signing in…")
        self.btn_login.set_enabled(False)
        self.login_msg.configure(text="")

        def work():
            st, resp = api("POST", "/login", {"email": email, "password": pwd})
            data = resp.get("data") or {}
            token = data.get("access_token")
            if st == 200 and token:
                self.token = token
                self.refresh_tok = data.get("refresh_token")
                self.user = data.get("user") or {}
                st2, r2 = self._api("GET", "/dvrs")
                self.dvrs = (r2.get("data") or []) if st2 == 200 else []
                self.after(0, self.screen_main)
            else:
                msg = resp.get("message") or "Sign in failed"
                self.after(0, lambda: (
                    self.login_msg.configure(text=msg),
                    self.btn_login.set_text("Sign in"),
                    self.btn_login.set_enabled(True),
                ))

        threading.Thread(target=work, daemon=True).start()

    # =============================================== screen 2 — workspace
    def screen_main(self):
        self._clear()
        self.codec = None

        # ---------- top bar ----------
        top = tk.Frame(self, bg=PANEL, height=52)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(top, text="NORIS", bg=PANEL, fg=CREAM,
                 font=("Segoe UI Light", 15)).pack(side="left", padx=(20, 4))
        tk.Label(top, text="LIVE WALLA", bg=PANEL, fg=GOLD,
                 font=("Segoe UI Semibold", 9)).pack(side="left", pady=(4, 0))

        self.tab = "add"
        self.grid_focus = None
        self.grid_failed = {}
        self.tab_btns = {}
        tabs = tk.Frame(top, bg=PANEL)
        tabs.pack(side="left", fill="y", padx=(36, 0))
        self._tab_button(tabs, "add", "Add camera")
        self._tab_button(tabs, "preview", "Live view")
        self._tab_button(tabs, "playback", "Playback")

        Btn(top, "Sign out", self.sign_out,
            kind="ghost").pack(side="right", padx=(0, 16), pady=8)
        Btn(top, "Open website", lambda: webbrowser.open(SITE_URL),
            kind="quiet").pack(side="right", padx=(0, 8), pady=8)
        tk.Label(top, text=f"{self.user.get('name','')} · {self.user.get('company','')}",
                 bg=PANEL, fg=MUTED, font=F_SM).pack(side="right", padx=14)

        # ---------- attribution, at the very bottom ----------
        credit = tk.Frame(self, bg=BG, height=26)
        credit.pack(side="bottom", fill="x")
        credit.pack_propagate(False)
        tk.Label(credit, text=CREDIT, bg=BG, fg=GOLD,
                 font=("Segoe UI Semibold", 8)).place(x=18, rely=.5, anchor="w")
        tk.Label(credit, text=PRODUCT, bg=BG, fg=MUTED,
                 font=("Segoe UI Semibold", 8)).place(relx=.5, rely=.5, anchor="center")
        tk.Label(credit, text=COPYRIGHT, bg=BG, fg=MUTED,
                 font=("Segoe UI", 8)).place(relx=1, x=-18, rely=.5, anchor="e")

        # ---------- status strip ----------
        bar = tk.Frame(self, bg=PANEL_2, height=30)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        self.status_lbl = tk.Label(bar, text="Ready", bg=PANEL_2, fg=MUTED,
                                   font=F_SM, anchor="w")
        self.status_lbl.pack(side="left", padx=16)
        self.env_lbl = tk.Label(bar, text="", bg=PANEL_2, fg=MUTED,
                                font=F_SM, anchor="e")
        self.env_lbl.pack(side="right", padx=16)



        # ---------- body: the "Add camera" tab ----------
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=18, pady=16)
        self.page_add = body
        # The form keeps its natural width; spare room goes to the preview side.
        body.columnconfigure(0, weight=0, minsize=430)
        body.columnconfigure(1, weight=1, minsize=330)
        body.rowconfigure(0, weight=1)

        self._build_form(body)
        self._build_activity(body)

        # ---------- "Live view" and "Playback" tabs, shown when picked ----------
        self.page_prev = self._build_preview_page()
        self.page_pb = self._build_playback_page()
        self._style_tabs()

        self._toggle_site()
        threading.Thread(target=self._check_env, daemon=True).start()
        # A viewer can only watch, so open straight on Live view.
        if self._is_viewer():
            self.show_tab("preview")

    def _is_viewer(self):
        return (self.user.get("role") or "").lower() == "viewer"

    # ---------- left: the form ----------
    def sign_out(self):
        """Return to the sign-in screen. Cameras already set up keep running."""
        if self.busy:
            messagebox.showinfo("Please wait",
                                "A camera is still being set up. Let it finish first.")
            return
        if self.added and not messagebox.askyesno(
                "Sign out",
                f"{len(self.added)} camera(s) were added in this session.\n\n"
                "They keep streaming after you sign out. Sign out now?"):
            return
        rt, self.refresh_tok = self.refresh_tok, None
        if rt:                                # end the session on the website too
            threading.Thread(target=api, args=("POST", "/logout", {"refresh_token": rt}),
                             daemon=True).start()
        self.token = None
        self.user = {}
        self.dvrs = []
        self.added = []
        self.last_dvr_id = None
        self.last_channel = 0
        self.codec = None
        self.screen_login()

    def _build_form(self, parent):
        left = tk.Frame(parent, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        tk.Label(left, text="Add a camera", bg=BG, fg=CREAM,
                 font=F_H1).pack(anchor="w")
        tk.Label(left, text="Everything else is handled for you.",
                 bg=BG, fg=MUTED, font=F_SM).pack(anchor="w", pady=(0, 12))

        c = card(left)
        c.pack(fill="both", expand=True)
        inner = tk.Frame(c, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=18, pady=14)
        inner.columnconfigure(1, weight=1)
        inner.columnconfigure(3, weight=1)

        def lbl(text, r, col=0):
            tk.Label(inner, text=text, bg=PANEL, fg=GOLD, font=F_LBL).grid(
                row=r, column=col, sticky="w", pady=(8, 2), padx=(0, 8))

        def put(w, r, col=1, span=1):
            w.grid(row=r, column=col, columnspan=span, sticky="ew",
                   pady=(8, 2), ipady=4, padx=(0, 8))
            return w

        self.refresh_dvrs()
        opts = ["+ New site"] + [f"{d['name']} — {d['location']}" for d in self.dvrs]
        pre = opts[0]
        if self.last_dvr_id is not None:
            for i, d in enumerate(self.dvrs):
                if d["id"] == self.last_dvr_id:
                    pre = opts[i + 1]
                    break

        lbl("SITE", 0)
        self.in_site = ttk.Combobox(inner, values=opts, state="readonly",
                                    style="N.TCombobox", font=F_BODY)
        self.in_site.set(pre)
        put(self.in_site, 0, 1, 3)
        self.in_site.bind("<<ComboboxSelected>>", lambda _e: self._toggle_site())

        lbl("SITE NAME", 1)
        self.in_sitename = put(entry(inner, "Head Office"), 1, 1, 3)

        tk.Frame(inner, bg=LINE, height=1).grid(row=2, column=0, columnspan=4,
                                                sticky="ew", pady=(12, 2))

        lbl("CAMERA NAME", 3)
        self.in_camname = put(entry(inner, "Front Gate"), 3, 1, 3)

        lbl("IP ADDRESS", 4)
        ipwrap = tk.Frame(inner, bg=PANEL)
        ipwrap.grid(row=4, column=1, columnspan=3, sticky="ew", pady=(8, 2), padx=(0, 8))
        guess = ".".join(local_ip().split(".")[:3]) + ".108"
        self.in_ip = entry(ipwrap, guess, width=18)
        self.in_ip.pack(side="left", fill="x", expand=True, ipady=4)
        Btn(ipwrap, "Scan", self.scan_network, kind="ghost").pack(side="left", padx=(8, 0))

        lbl("USERNAME", 5)
        self.in_user = put(entry(inner, "admin", width=12), 5, 1)
        lbl("PASSWORD", 5, 2)
        self.in_pwd = put(entry(inner, show="•", width=12), 5, 3)

        lbl("BRAND", 6)
        self.in_brand = ttk.Combobox(inner, state="readonly", style="N.TCombobox",
                                     font=F_BODY, width=12,
                                     values=["dahua", "hikvision", "cpplus",
                                             "uniview", "secureye", "generic"])
        self.in_brand.set("dahua")
        put(self.in_brand, 6, 1)

        lbl("CHANNEL", 6, 2)
        self.in_chan = put(entry(inner, str(self.last_channel + 1), width=6), 6, 3)

        lbl("QUALITY", 7)
        self.in_qual = ttk.Combobox(inner, state="readonly", style="N.TCombobox",
                                    font=F_BODY,
                                    values=["Main — full resolution",
                                            "Sub — lighter on this PC"])
        self.in_qual.set("Main — full resolution")
        put(self.in_qual, 7, 1, 3)

        lbl("DELIVERY", 8)
        self.in_deliver = ttk.Combobox(inner, state="readonly", style="N.TCombobox",
                                       font=F_BODY,
                                       values=["Detect automatically",
                                               "Local — this site is reachable",
                                               "Via streaming server — no public IP"])
        self.in_deliver.set("Detect automatically")
        put(self.in_deliver, 8, 1, 3)

        lbl("SAVE TO", 9)
        self.in_root = put(entry(inner, DEFAULT_ROOT, width=12), 9, 1)
        # Record on this PC for playback, keeping this many days.
        lbl("RECORD", 9, 2)
        self.in_keep = ttk.Combobox(inner, state="readonly", style="N.TCombobox",
                                    font=F_BODY, width=7,
                                    values=[keep_label(d) for d in REC_KEEP_DAYS])
        self.in_keep.set(keep_label(REC_DEFAULT))
        put(self.in_keep, 9, 3)

        for w in (self.in_ip, self.in_user, self.in_pwd, self.in_chan):
            w.bind("<KeyRelease>", lambda _e: self._details_changed())
        for cb in (self.in_brand, self.in_qual):
            cb.bind("<<ComboboxSelected>>", lambda _e: self._details_changed())

        act = tk.Frame(inner, bg=PANEL)
        act.grid(row=10, column=0, columnspan=4, sticky="ew", pady=(18, 2))
        # Fixed width: the label switches to "Stop preview" without shifting things.
        self.btn_test = Btn(act, "Test camera", self.test_camera, kind="ghost", width=11)
        self.btn_test.pack(side="left")
        self.btn_prereq = Btn(act, "Install FFmpeg & IIS", self.install_prereqs, kind="ghost")
        self.btn_prereq.pack(side="left", padx=(10, 0))
        self.btn_go = Btn(act, "Set up and start", self.start_wizard, kind="primary")
        self.btn_go.pack(side="left", padx=10)

    # ---------- right: live preview + activity + session list ----------
    def _build_activity(self, parent):
        right = tk.Frame(parent, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(3, weight=3)
        right.rowconfigure(5, weight=1)
        right.columnconfigure(0, weight=1)

        self._build_preview(right)

        head = tk.Frame(right, bg=BG)
        head.grid(row=2, column=0, sticky="ew")
        tk.Label(head, text="Activity", bg=BG, fg=CREAM, font=F_H2).pack(side="left")
        Btn(head, "Clear", self._clear_log, kind="quiet").pack(side="right")

        logwrap = card(right)
        logwrap.grid(row=3, column=0, sticky="nsew", pady=(8, 14))
        # width=1: fill the column rather than demand Tk's default 80 characters,
        # which squeezed the form and clipped its buttons.
        self.logbox = tk.Text(logwrap, bg=PANEL_2, fg=TEXT, relief="flat",
                              font=F_MONO, state="disabled", wrap="word",
                              padx=12, pady=10, highlightthickness=0, width=1)
        sb = tk.Scrollbar(logwrap, command=self.logbox.yview, relief="flat",
                          bg=PANEL, troughcolor=PANEL_2, borderwidth=0,
                          activebackground=LINE)
        self.logbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.logbox.pack(side="left", fill="both", expand=True)
        for tag, col in (("info", TEXT), ("ok", OK), ("warn", WARN),
                         ("bad", BAD), ("dim", MUTED)):
            self.logbox.tag_configure(tag, foreground=col)

        tk.Label(right, text="Added in this session", bg=BG, fg=CREAM,
                 font=F_H2).grid(row=4, column=0, sticky="w")

        listwrap = card(right)
        listwrap.grid(row=5, column=0, sticky="nsew", pady=(8, 0))
        self.addedbox = tk.Text(listwrap, bg=PANEL_2, fg=TEXT, relief="flat",
                                font=F_SM, state="disabled", wrap="word",
                                padx=12, pady=8, highlightthickness=0, height=4,
                                width=1)
        self.addedbox.pack(fill="both", expand=True)
        self.addedbox.tag_configure("cam", foreground=OK)
        self.addedbox.tag_configure("url", foreground=MUTED)
        self._render_added()

    def _build_preview(self, right):
        head = tk.Frame(right, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(head, text="Live preview", bg=BG, fg=CREAM, font=F_H2).pack(side="left")
        self.pv_badge = tk.Label(head, text="", bg=BG, fg=MUTED, font=F_LBL)
        self.pv_badge.pack(side="right")

        wrap = card(right)
        wrap.grid(row=1, column=0, sticky="ew", pady=(8, 14))
        # A 16:9 picture area that follows the column's width.
        self.pv_box = tk.Frame(wrap, bg=VIDEO, height=216)
        self.pv_box.pack(fill="x")
        self.pv_box.pack_propagate(False)
        right.bind("<Configure>", self._pv_fit, add="+")
        self.pv_view = tk.Label(self.pv_box, bg=VIDEO, fg=VIDEO_T, font=F_SM,
                                justify="center", wraplength=300, bd=0,
                                padx=0, pady=0)
        self.pv_view.place(relx=.5, rely=.5, anchor="center")
        self._pv_show_text("Press “Test camera” to see the live picture here.")

    def _clear_log(self):
        if self.logbox:
            self.logbox.configure(state="normal")
            self.logbox.delete("1.0", "end")
            self.logbox.configure(state="disabled")

    def _render_added(self):
        self.addedbox.configure(state="normal")
        self.addedbox.delete("1.0", "end")
        if not self.added:
            self.addedbox.insert("end", "Nothing yet — your cameras will appear here.", "url")
        else:
            for c in self.added:
                self.addedbox.insert("end", f"✔ {c['name']}\n", "cam")
                self.addedbox.insert("end", f"   {c['url']}\n", "url")
        self.addedbox.configure(state="disabled")

    # ============================================== tabs + Live view tab
    def _tab_button(self, parent, key, text):
        f = tk.Frame(parent, bg=PANEL)
        f.pack(side="left", fill="y", padx=(0, 4))
        bar = tk.Frame(f, bg=PANEL, height=3)       # gold underline when active
        bar.pack(side="bottom", fill="x")
        lbl = tk.Label(f, text=text, bg=PANEL, font=("Segoe UI Semibold", 10),
                       cursor="hand2", padx=14)
        lbl.pack(side="top", fill="both", expand=True)
        for w in (f, lbl):
            w.bind("<Button-1>", lambda _e: self.show_tab(key))
        lbl.bind("<Enter>", lambda _e: self.tab != key and lbl.configure(fg=TEXT))
        lbl.bind("<Leave>", lambda _e: self._style_tabs())
        self.tab_btns[key] = (lbl, bar)

    def _style_tabs(self):
        for key, (lbl, bar) in self.tab_btns.items():
            on = key == self.tab
            lbl.configure(fg=CREAM if on else MUTED)
            bar.configure(bg=GOLD if on else PANEL)

    def show_tab(self, key):
        if key == self.tab:
            return
        old, self.tab = self.tab, key
        self._style_tabs()
        # Nothing plays while it can't be seen.
        if old == "add":
            self.stop_preview()
        elif old == "preview":
            self._grid_stop()
        elif old == "playback":
            self.pb_stop()
        pages = {"add": self.page_add, "preview": self.page_prev, "playback": self.page_pb}
        pages[old].pack_forget()
        pages[key].pack(fill="both", expand=True, padx=18, pady=16)
        if key == "preview":
            self.grid_focus = None
            self._grid_refresh()
        elif key == "playback":
            self._pb_enter()

    def load_added_cameras(self, done):
        """Find the added cameras: those on the account that are set up on
        this PC (their start scripts hold the camera logins). Old start
        scripts for cameras no longer on the account are left out. Runs in
        the background, then calls done(cams, note) on the main thread."""
        self.cams_gen += 1
        gen = self.cams_gen
        root = self._save_root()

        def work():
            local = find_local_cameras(root)
            st, resp = self._api("GET", "/cameras")
            data = resp.get("data") if st == 200 else None
            if isinstance(data, list):
                acct = {c.get("stream_name"): c for c in data
                        if isinstance(c, dict) and c.get("stream_name")}
                cams = [dict(c, name=acct[c["stream"]].get("name") or c["name"],
                             location=acct[c["stream"]].get("location") or "")
                        for c in local if c["stream"] in acct]
                elsewhere = len(set(acct) - {c["stream"] for c in cams})
                note = f"Cameras added to your account and set up on this PC ({root})."
                if elsewhere:
                    note += f"  {elsewhere} more are set up on other PCs."
            else:
                cams = local
                note = ("Couldn't reach the website, so this shows every camera "
                        f"set up on this PC ({root}).")
            try:
                self.after(0, lambda: gen == self.cams_gen and done(cams, note))
            except (RuntimeError, tk.TclError):
                pass                          # the window was closed meanwhile

        threading.Thread(target=work, daemon=True).start()

    def load_live_cameras(self, done):
        """Every camera on the account, as the website's Live View lists them
        (GET /live: any role may ask, viewers included). One set up on this PC
        plays straight from the camera, as before; any other plays the stream
        the website plays. If the website can't be reached, this PC's own
        cameras are shown instead. Runs in the background, then calls
        done(cams, note) on the main thread."""
        self.cams_gen += 1
        gen = self.cams_gen
        root = self._save_root()

        def work():
            local = find_local_cameras(root)
            st, resp = self._api("GET", "/live")
            data = resp.get("data") if st == 200 else None
            if isinstance(data, list):
                here = {c["stream"]: c for c in local}
                cams = []
                for c in data:
                    if not isinstance(c, dict):
                        continue
                    stream = c.get("stream_name") or ""
                    cam = {"stream": stream, "name": c.get("name") or stream or "Camera",
                           "location": c.get("location") or ""}
                    if stream in here:
                        cam.update(url=here[stream]["url"], sub_url=here[stream]["sub_url"],
                                   kind="rtsp")
                    else:
                        cam.update(url=c.get("hls_url") or "", sub_url=None, kind="hls")
                    cams.append(cam)
                note = "Every camera on your account, as on the website."
                n_here = sum(c["kind"] == "rtsp" for c in cams)
                if n_here:
                    note += (f"  {'The one' if n_here == 1 else f'The {n_here}'} set up "
                             "on this PC play straight from the camera.")
            else:
                cams = local
                note = ("Couldn't load your cameras from the website, so this shows "
                        f"only those set up on this PC ({root}).")
            try:
                self.after(0, lambda: gen == self.cams_gen and done(cams, note))
            except (RuntimeError, tk.TclError):
                pass                          # the window was closed meanwhile

        threading.Thread(target=work, daemon=True).start()

    def _build_preview_page(self):
        page = tk.Frame(self, bg=BG)

        tk.Label(page, text="Live view", bg=BG, fg=CREAM, font=F_H1).pack(anchor="w")
        # anchor="w": a long folder path is cut at the end, not the start.
        self.grid_sub = tk.Label(page, text="", bg=BG, fg=MUTED, font=F_SM, anchor="w")
        self.grid_sub.pack(fill="x")

        bar = tk.Frame(page, bg=BG)
        bar.pack(fill="x", pady=(10, 12))
        # Right-hand buttons are packed first so nothing squeezes them out.
        Btn(bar, "Refresh", self._grid_retry_all, kind="quiet").pack(side="right")
        self.grid_back = Btn(bar, "◀  All cameras", self._grid_all, kind="ghost")
        self.grid_count = tk.Label(bar, text="", bg=BG, fg=MUTED, font=F_SM)
        self.grid_count.pack(side="right", padx=14)

        tk.Label(bar, text="SITE", bg=BG, fg=GOLD, font=F_LBL).pack(side="left", padx=(0, 6))
        self.grid_site = ttk.Combobox(bar, state="readonly", style="N.TCombobox",
                                      font=F_BODY, width=24, values=[ALL_SITES])
        self.grid_site.set(ALL_SITES)
        self.grid_site.pack(side="left", ipady=3, padx=(0, 18))
        self.grid_site.bind("<<ComboboxSelected>>", lambda _e: self._grid_pick_site())

        tk.Label(bar, text="SHOW", bg=BG, fg=GOLD, font=F_LBL).pack(side="left", padx=(0, 6))
        self.grid_size_btns = {}
        for n in GRID_SIZES:
            b = Btn(bar, str(n), lambda n=n: self._grid_pick_size(n), small=True)
            b.pack(side="left", padx=(0, 4))
            self.grid_size_btns[n] = b
        self._grid_style_sizes()

        # Page arrows, shown only when there is more than one page.
        self.grid_nav = tk.Frame(bar, bg=BG)
        Btn(self.grid_nav, "‹", lambda: self._grid_turn(-1), small=True).pack(side="left")
        self.grid_pages = tk.Label(self.grid_nav, text="", bg=BG, fg=TEXT, font=F_SM, padx=8)
        self.grid_pages.pack(side="left")
        Btn(self.grid_nav, "›", lambda: self._grid_turn(1), small=True).pack(side="left")

        self.grid_area = tk.Frame(page, bg=BG)
        self.grid_area.pack(fill="both", expand=True)
        self.grid_area.bind("<Configure>", self._grid_resized)
        return page

    def _grid_refresh(self):
        """Load the account's cameras again and show them."""
        if self.tab != "preview":
            return
        if not self.ffmpeg:
            self.ffmpeg = find_ffmpeg()
        self._grid_stop()
        for w in self.grid_area.winfo_children():
            w.destroy()
        self.grid_count.configure(text="")
        self.grid_nav.pack_forget()
        self.grid_back.pack_forget()
        if not self.ffmpeg:
            self._grid_need_ffmpeg()
            return
        self.grid_loading = True
        self.grid_sub.configure(text="Looking for your cameras…")

        def done(cams, note):
            self.grid_loading = False
            if self.tab != "preview":
                return
            self.grid_cams = cams
            if self.grid_focus and self.grid_focus not in cams:
                self.grid_focus = None
            sites = sorted({c["location"] or UNASSIGNED for c in cams}, key=str.lower)
            self.grid_site.configure(values=[ALL_SITES, *sites])
            if self.grid_site.get() not in sites:
                self.grid_site.set(ALL_SITES)
            self.grid_sub.configure(text=f"{note}  Double-click one to enlarge it.")
            self.update_idletasks()
            self._grid_layout()

        self.load_live_cameras(done)

    def _grid_need_ffmpeg(self):
        """Live view plays video with ffmpeg: offer to install it."""
        self.grid_sub.configure(text="Live view plays video with ffmpeg, "
                                     "which isn't on this PC yet.")
        msg = tk.Frame(self.grid_area, bg=BG)
        msg.place(relx=.5, rely=.4, anchor="center")
        tk.Label(msg, text="ffmpeg is needed to show video", bg=BG, fg=CREAM,
                 font=F_H2).pack()
        tk.Label(msg, text="It's free and installs in a minute or two.",
                 bg=BG, fg=MUTED, font=F_SM).pack(pady=(4, 14))

        def install():
            if self.busy:
                return
            self._lock(True)
            btn.set_enabled(False)
            btn.set_text("Installing ffmpeg…")
            self.status("Installing ffmpeg…", GOLD)

            def work():
                ok = self.ensure_ffmpeg()
                try:
                    self.after(0, lambda: finish(ok))
                except (RuntimeError, tk.TclError):
                    pass

            threading.Thread(target=work, daemon=True).start()

        def finish(ok):
            self._lock(False)
            self.status("ffmpeg ready" if ok else "ffmpeg not installed", OK if ok else BAD)
            if self.tab == "preview":
                self._grid_refresh()

        btn = Btn(msg, "Install ffmpeg", install, kind="primary")
        btn.pack()

    def _grid_visible(self):
        """The cameras the SITE filter lets through."""
        site = self.grid_site.get()
        if site == ALL_SITES:
            return self.grid_cams
        return [c for c in self.grid_cams if (c["location"] or UNASSIGNED) == site]

    def _grid_pick_site(self):
        self.grid_page = 0
        self.grid_focus = None
        self._grid_layout()

    def _grid_pick_size(self, n):
        # Keep the first camera on screen in view at the new size.
        self.grid_page = self.grid_page * self.grid_per_page // n
        self.grid_per_page = n
        self.grid_focus = None
        self._grid_style_sizes()
        self._grid_layout()

    def _grid_style_sizes(self):
        for n, b in self.grid_size_btns.items():
            b.set_kind("primary" if n == self.grid_per_page else "ghost")

    def _grid_turn(self, step):
        pages = max(1, -(-len(self._grid_visible()) // self.grid_per_page))
        self.grid_page = (self.grid_page + step) % pages
        self.grid_focus = None
        self._grid_layout()

    def _grid_retry_all(self):
        """The Refresh button: look again, and give refused cameras another go."""
        self.grid_failed.clear()
        self._grid_refresh()

    def _grid_stop(self):
        self.grid_gen += 1                    # cancels pending starts and the counter
        for t in self.grid_tiles:
            t.stop()
        self.grid_tiles = []

    def _grid_layout(self):
        """Build tiles that fill the area as large as they can, then start them."""
        if self.grid_loading or not self.ffmpeg:
            return            # "Looking for your cameras…" or "install ffmpeg" stays
        self._grid_stop()
        area = self.grid_area
        for w in area.winfo_children():
            w.destroy()
        if self.grid_focus:
            self.grid_back.pack(side="right", padx=(0, 10), before=self.grid_count)
        else:
            self.grid_back.pack_forget()

        cams = self._grid_visible()
        pages = 1
        if self.grid_focus:
            first, shown, total = 0, [self.grid_focus], 1
        else:
            n = self.grid_per_page
            pages = max(1, -(-len(cams) // n))
            self.grid_page = min(self.grid_page, pages - 1)
            first, total = self.grid_page * n, len(cams)
            shown = cams[first:first + n]
        if pages > 1:
            self.grid_pages.configure(text=f"{self.grid_page + 1} / {pages}")
            self.grid_nav.pack(side="left", padx=(14, 0))
        else:
            self.grid_nav.pack_forget()

        if not shown:
            self.grid_count.configure(text="")
            msg = tk.Frame(area, bg=BG)
            msg.place(relx=.5, rely=.4, anchor="center")
            tk.Label(msg, text="No cameras yet", bg=BG, fg=CREAM, font=F_H2).pack()
            if self._is_viewer():
                tk.Label(msg, text="No cameras have been shared with you yet. "
                                   "Ask an owner to add them.",
                         bg=BG, fg=MUTED, font=F_SM).pack(pady=(4, 0))
                return
            tk.Label(msg, text="Add one on the “Add camera” tab and it will appear here.",
                     bg=BG, fg=MUTED, font=F_SM).pack(pady=(4, 14))
            Btn(msg, "Add a camera", lambda: self.show_tab("add"),
                kind="primary").pack()
            return

        W = max(320, area.winfo_width())
        H = max(200, area.winfo_height())
        gap, extra = 12, PreviewTile.HEAD + 2
        # Pick the column count that gives the biggest 16:9 pictures.
        best = None
        for cols in range(1, len(shown) + 1):
            rows = -(-len(shown) // cols)
            cw = (W - gap * (cols - 1)) // cols - 2
            ch = (H - gap * (rows - 1)) // rows - extra
            vw = min(cw, ch * 16 // 9)
            if best is None or vw > best[0]:
                best = (vw, cols)
        vw, cols = best
        vw = max(160, vw) // 2 * 2
        vh = (vw * 9 // 16) // 2 * 2
        # Small tiles use the lighter sub stream; a big picture uses the main one.
        prefer_sub = vw <= 640
        fps = PV_FPS if len(shown) <= 4 else 8

        inner = tk.Frame(area, bg=BG)
        inner.place(relx=.5, y=0, anchor="n")
        gen = self.grid_gen
        # Name the site on each tile while cameras of several sites are mixed.
        mixed = self.grid_site.get() == ALL_SITES
        for i, cam in enumerate(shown):
            t = PreviewTile(inner, self, cam, vw, vh, fps, prefer_sub, self._grid_open,
                            subtitle=cam.get("location", "") if mixed else "")
            r, c = divmod(i, cols)
            t.grid(row=r, column=c, padx=(0 if c == 0 else gap, 0),
                   pady=(0 if r == 0 else gap, 0))
            self.grid_tiles.append(t)
            # Stagger the starts so the cameras aren't all asked at once.
            self.after(i * 200, lambda t=t: gen == self.grid_gen and t.start())

        self.grid_size = (W, H)
        self.grid_range = (first, len(shown), total)
        self._grid_status(gen)

    def _grid_status(self, gen):
        if gen != self.grid_gen:
            return
        first, n, total = self.grid_range
        live = sum(t.live for t in self.grid_tiles)
        if total > n:
            text = f"{first + 1}–{first + n} of {total}  ·  {live} live"
        else:
            text = f"{n} camera{'s' if n != 1 else ''}  ·  {live} live"
        self.grid_count.configure(text=text, fg=OK if n and live == n else MUTED)
        self.after(1000, lambda: self._grid_status(gen))

    def _grid_resized(self, _e):
        if self.tab != "preview":
            return
        if self.grid_job:
            self.after_cancel(self.grid_job)
        self.grid_job = self.after(400, self._grid_relayout_if_resized)

    def _grid_relayout_if_resized(self):
        self.grid_job = None
        if self.tab != "preview" or not self.grid_area:
            return
        size = (self.grid_area.winfo_width(), self.grid_area.winfo_height())
        if self.grid_size and all(abs(a - b) < 16 for a, b in zip(size, self.grid_size)):
            return
        self._grid_layout()

    def _grid_open(self, cam):
        """Double-click: show one camera large, or go back to all of them."""
        self.grid_focus = None if self.grid_focus else cam
        self._grid_layout()

    def _grid_all(self):
        self.grid_focus = None
        self._grid_layout()

    # ================================================ Playback tab
    #
    # Plays the recordings this PC makes (see "recording" at the top), or
    # straight from the recorder's own disk (see playback_url), as FROM says.
    # The RECORD ON THIS PC row turns recording on or off for a camera and
    # sets how many days are kept.
    #
    # TIMELINE / SAVING CLIPS - left for your team. The hooks:
    #   self.pb_timeline_slot      empty frame between the picture and the
    #                              controls; put the timeline widget in it.
    #   self.playback_seek(dt)     play from a datetime (what a timeline click
    #                              should call).
    #   self.playback_position()   where playback is now, for the cursor.
    #   list_recordings(rec_folder(root, cam["stream"]))
    #                              this PC's recordings and the times they
    #                              cover: shade those on the timeline. A clip
    #                              is  ffmpeg -ss <s> -i <file> -t <s> -c copy
    #   playback_url(cam["url"], start, end)
    #                              the recorder address for a time range, which
    #                              is all that saving a clip needs.
    #
    PB_FROM_PC  = "This PC"
    PB_FROM_NVR = "Recorder (DVR/NVR)"

    def _build_playback_page(self):
        page = tk.Frame(self, bg=BG)

        head = tk.Frame(page, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="Playback", bg=BG, fg=CREAM, font=F_H1).pack(anchor="w")
        tk.Label(head, text="Plays the recordings saved on this PC, or straight from the "
                            "recorder's own disk. Neither affects the live stream.\nFrom the "
                            "recorder, check the time printed on the picture: one with no "
                            "footage for that moment may show live video instead.",
                 bg=BG, fg=MUTED, font=F_SM, anchor="w", justify="left").pack(
                     fill="x", pady=(0, 12))

        # ---- what to play
        pick = card(page)
        pick.pack(fill="x")
        row = tk.Frame(pick, bg=PANEL)
        row.pack(fill="x", padx=14, pady=10)

        def lbl(text):
            tk.Label(row, text=text, bg=PANEL, fg=GOLD, font=F_LBL).pack(
                side="left", padx=(0, 6))

        lbl("CAMERA")
        self.pb_cam = ttk.Combobox(row, state="readonly", style="N.TCombobox",
                                   font=F_BODY, width=30)
        self.pb_cam.pack(side="left", ipady=3, padx=(0, 16))
        self.pb_cam.bind("<<ComboboxSelected>>",
                         lambda _e: (self.pb_stop(), self._pb_rec_refresh()))
        lbl("FROM")
        self.pb_src = ttk.Combobox(row, state="readonly", style="N.TCombobox",
                                   font=F_BODY, width=17,
                                   values=[self.PB_FROM_PC, self.PB_FROM_NVR])
        self.pb_src.set(self.PB_FROM_PC)
        self.pb_src.pack(side="left", ipady=3, padx=(0, 16))
        self.pb_src.bind("<<ComboboxSelected>>", lambda _e: self.pb_stop())
        lbl("DATE")
        self.pb_date = entry(row, width=11)
        self.pb_date.pack(side="left", ipady=4, padx=(0, 16))
        lbl("TIME")
        self.pb_time = entry(row, width=9)
        self.pb_time.pack(side="left", ipady=4, padx=(0, 16))
        for e in (self.pb_date, self.pb_time):
            e.bind("<Return>", lambda _e: self.pb_play())
        Btn(row, "Play", self.pb_play, kind="primary").pack(side="left")

        # ---- recording on this PC, for the camera picked
        tk.Frame(pick, bg=LINE, height=1).pack(fill="x", padx=14)
        rec = tk.Frame(pick, bg=PANEL)
        rec.pack(fill="x", padx=14, pady=10)
        tk.Label(rec, text="RECORD ON THIS PC", bg=PANEL, fg=GOLD, font=F_LBL).pack(
            side="left", padx=(0, 6))
        self.pb_keep = ttk.Combobox(rec, state="readonly", style="N.TCombobox",
                                    font=F_BODY, width=7,
                                    values=[keep_label(d) for d in REC_KEEP_DAYS])
        self.pb_keep.pack(side="left", ipady=3, padx=(0, 10))
        self.pb_keep_btn = Btn(rec, "Save", self.pb_save_recording, kind="ghost")
        self.pb_keep_btn.pack(side="left")
        self.pb_rec_info = tk.Label(rec, text="", bg=PANEL, fg=MUTED, font=F_SM,
                                    anchor="w")
        self.pb_rec_info.pack(side="left", fill="x", expand=True, padx=(16, 0))

        # ---- controls, along the bottom
        ctl = tk.Frame(page, bg=BG)
        ctl.pack(side="bottom", fill="x", pady=(10, 0))
        for text, secs in (("«  10 min", -600), ("‹  1 min", -60)):
            Btn(ctl, text, lambda s=secs: self.pb_jump(s),
                kind="ghost").pack(side="left", padx=(0, 6))
        self.pb_btn_pause = Btn(ctl, "Pause", self.pb_pause, kind="ghost", width=7)
        self.pb_btn_pause.pack(side="left", padx=(0, 6))
        for text, secs in (("1 min  ›", 60), ("10 min  »", 600)):
            Btn(ctl, text, lambda s=secs: self.pb_jump(s),
                kind="ghost").pack(side="left", padx=(0, 6))
        Btn(ctl, "Stop", self.pb_stop, kind="quiet").pack(side="right")
        self.pb_pos = tk.Label(ctl, text="", bg=BG, fg=CREAM,
                               font=("Segoe UI Semibold", 11))
        self.pb_pos.pack(side="right", padx=14)

        # TIMELINE: your team's timeline goes in here. Empty, it takes no room.
        self.pb_timeline_slot = tk.Frame(page, bg=BG)
        self.pb_timeline_slot.pack(side="bottom", fill="x")

        # ---- the picture
        vid = card(page)
        vid.pack(fill="both", expand=True, pady=(12, 0))
        bar = tk.Frame(vid, bg=PANEL, height=PreviewTile.HEAD)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        self.pb_badge = tk.Label(bar, text="", bg=PANEL, fg=MUTED, font=F_LBL)
        self.pb_badge.pack(side="right", padx=8)
        self.pb_title = tk.Label(bar, text="", bg=PANEL, fg=CREAM,
                                 font=("Segoe UI Semibold", 9), anchor="w")
        self.pb_title.pack(side="left", padx=(8, 4))
        self.pb_box = tk.Frame(vid, bg=VIDEO)
        self.pb_box.pack(fill="both", expand=True)
        self.pb_view = tk.Label(self.pb_box, bg=VIDEO, fg=VIDEO_T, font=F_SM,
                                justify="center", wraplength=520, bd=0,
                                padx=0, pady=0)
        self.pb_view.place(relx=.5, rely=.5, anchor="center")
        return page

    def _pb_enter(self):
        """Opening the tab: list the cameras; offer ten minutes ago to start."""
        if not self.pb_date.get().strip():
            self._pb_set_fields((datetime.now() - timedelta(minutes=10)).replace(second=0))
        self.pb_title.configure(text="")
        self._pb_badge("", MUTED)
        self._pb_show_text("Pick a camera and a time, then press Play.")
        self._pb_load_cams()

    def _pb_load_cams(self):
        keep = self.pb_cam.get()
        self.pb_cam.configure(values=[])
        self.pb_cam.set("Looking for your cameras…")

        def done(cams, _note):
            self.pb_cams = cams
            self.pb_labels = self._pb_labels(cams)
            self.pb_cam.configure(values=self.pb_labels)
            if keep in self.pb_labels:
                self.pb_cam.set(keep)
            else:
                self.pb_cam.set(self.pb_labels[0] if self.pb_labels else "")
            self._pb_rec_refresh()
            if not cams and self.pb_s is None:
                self._pb_show_text("No added cameras on this PC yet.\n"
                                   "Add one on the “Add camera” tab.")

        self.load_added_cameras(done)

    @staticmethod
    def _pb_labels(cams):
        labels = [f"{c['name']} — {c['location']}" if c.get("location") else c["name"]
                  for c in cams]
        # Same name twice: tell them apart by their stream name.
        return [f"{lab}  ({c['stream']})" if labels.count(lab) > 1 else lab
                for lab, c in zip(labels, cams)]

    def _pb_selected(self):
        try:
            return self.pb_cams[self.pb_labels.index(self.pb_cam.get())]
        except (AttributeError, ValueError, IndexError):
            return None

    def _pb_fields_time(self):
        text = f"{self.pb_date.get().strip()} {self.pb_time.get().strip()}"
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                pass
        return None

    def _pb_set_fields(self, when):
        for e, value in ((self.pb_date, f"{when:%Y-%m-%d}"),
                         (self.pb_time, f"{when:%H:%M:%S}")):
            e.delete(0, "end")
            e.insert(0, value)

    def pb_play(self):
        cam = self._pb_selected()
        if not cam:
            self._pb_show_text("Pick a camera first.")
            return
        when = self._pb_fields_time()
        if when is None:
            self._pb_show_text("Enter the date as YYYY-MM-DD and the time as "
                               "HH:MM or HH:MM:SS.")
            return
        self.playback_seek(when, cam)

    def playback_seek(self, when, cam=None, _cont=False):
        """Play `cam` (default: the camera picked) from `when`, a datetime,
        from this PC's recordings or from the recorder, as FROM says.

        TIMELINE: this is the call a timeline needs - a click on it should
        call self.playback_seek(that_moment).
        """
        cam = cam or self._pb_selected()
        if not cam or self.pb_box is None:
            return
        if self._pb_from_pc():
            self._pb_local_seek(when, cam, _cont)
            return
        when = min(when, datetime.now() - timedelta(seconds=15))   # not recorded yet
        url = playback_url(cam["url"], when, when + timedelta(seconds=PB_WINDOW_S))
        self._pb_reset(cam, when)
        if not url:
            self._pb_badge("NOT SUPPORTED", BAD)
            self._pb_show_text("Playback isn't available for this kind of camera.\n"
                               "It works with Dahua, CP Plus, Secureye, Hikvision "
                               "and Uniview recorders.")
            return
        self._pb_open(cam, url, when, _cont)

    def _pb_from_pc(self):
        return self.pb_src.get() != self.PB_FROM_NVR

    def _pb_reset(self, cam, when):
        """End what is playing and show `cam` at `when`, ready to play."""
        self._pb_kill()
        self.pb_paused_at = None
        self.pb_btn_pause.set_text("Pause")
        self.pb_title.configure(text=cam["name"])
        self._pb_set_fields(when)

    def _pb_open(self, cam, url, start, cont, seek=None, **extra):
        """Start playing `url`, a recorder address or a recording on this PC,
        whose first picture is the moment `start`. Returns the session, or
        None if it could not start. `extra` is kept on the session."""
        if not self.ffmpeg:
            self.ffmpeg = find_ffmpeg()
        if not self.ffmpeg:
            self._pb_badge("NO FFMPEG", BAD)
            self._pb_show_text("ffmpeg is missing.\nInstall it on the “Add camera” tab.")
            return None

        w = max(320, self.pb_box.winfo_width()) // 2 * 2
        h = max(180, self.pb_box.winfo_height()) // 2 * 2
        try:
            # A few threads at most: the live stream keeps the rest of the CPU.
            s = open_preview(self.ffmpeg, url, w, h, fps=PB_FPS, realtime=True,
                             seek=seek, threads=PB_THREADS)
        except OSError as e:
            self._pb_badge("ERROR", BAD)
            self._pb_show_text(f"Could not start playback:\n{e}")
            return None
        s.cam, s.start, s.cont = cam, start, cont
        for k, v in extra.items():
            setattr(s, k, v)
        self.pb_s = s
        if self.pb_img is None or (self.pb_img.width(), self.pb_img.height()) != (w, h):
            self.pb_img = tk.PhotoImage(width=w, height=h)
            self._pb_show_text("Finding the recording…")
        elif not cont:                        # carrying on keeps the last picture
            self._pb_show_text("Finding the recording…")
        self._pb_badge("LOADING…", GOLD)
        self._pb_update_pos()
        self.after(PV_TICK_MS, lambda: self._pb_tick(s))
        return s

    # ---------- playing this PC's recordings
    def _pb_local_seek(self, when, cam, cont=False):
        """playback_seek, for the recordings on this PC."""
        files = list_recordings(rec_folder(self._save_root(), cam["stream"]))
        when = min(when, datetime.now() - timedelta(seconds=REC_LAG_S))
        pick = pick_recording(files, when)
        if pick is None:
            self._pb_reset(cam, when)
            if files:
                self._pb_badge("ENDED", MUTED)
                self._pb_show_text(f"No more recording after "
                                   f"{files[-1][1]:%d %b %Y, %H:%M:%S}.")
            else:
                self._pb_badge("NOT RECORDED", BAD)
                self._pb_show_text("Nothing has been recorded on this PC for this camera.\n"
                                   "Turn recording on below, or set FROM to the recorder.")
            self._pb_update_pos()
            return
        i, offset = pick
        self._pb_local_play(cam, files[i], offset, cont)

    def _pb_local_play(self, cam, rec, offset, cont, skips=0):
        """Play one recording file, `offset` seconds in."""
        start, _end, path, _size = rec
        at = start + timedelta(seconds=offset)
        self._pb_reset(cam, at)
        self._pb_open(cam, path, at, cont, seek=offset,
                      path=path, file_start=start, skips=skips)

    def _pb_local_ended(self, s):
        """A recording file stopped playing: carry on into the next one."""
        pos = s.start + timedelta(seconds=s.decoded / PB_FPS)
        later = [f for f in list_recordings(os.path.dirname(s.path))
                 if f[0] > s.file_start]
        if later and (s.frames or s.skips < 3):
            # On to the next file, across any gap. One that won't play is
            # skipped, but not endlessly.
            self._pb_local_play(s.cam, later[0], 0.0, True,
                                skips=0 if s.frames else s.skips + 1)
            return
        if not later and s.frames >= PB_FPS * 2:
            # The newest file, still being recorded: pick up where we got to.
            self._pb_local_seek(pos, s.cam, cont=True)
            return

        self._pb_set_fields(pos)
        if s.frames or s.cont:
            self._pb_badge("ENDED", MUTED)
            self._pb_show_text(f"No more recording after {pos:%d %b %Y, %H:%M:%S}.")
        else:
            last = next((t for t in reversed(s.tail) if t.strip()), "")
            self._pb_badge("CAN'T PLAY", BAD)
            self._pb_show_text("This recording could not be played."
                               + (f"\n{last[:140]}" if last else ""))
        self._pb_update_pos()

    # ---------- RECORD ON THIS PC
    def _save_root(self):
        return self.in_root.get().strip().rstrip("\\") or DEFAULT_ROOT

    def _pb_rec_refresh(self):
        """Show whether the camera picked is being recorded, and how much."""
        cam = self._pb_selected()
        if not cam:
            self.pb_keep.set("")
            self.pb_rec_info.configure(text="")
            return
        root, stream = self._save_root(), cam["stream"]
        days = read_keep_days(root, stream)
        label = keep_label(days)
        if label not in self.pb_keep["values"]:    # set by hand in the script
            self.pb_keep.configure(values=[*self.pb_keep["values"], label])
        self.pb_keep.set(label)
        self.pb_rec_info.configure(text="Checking…", fg=MUTED)

        def work():
            info = recording_summary(rec_folder(root, stream))
            try:
                self.after(0, lambda: self._pb_rec_show(stream, days, info))
            except (RuntimeError, tk.TclError):
                pass                          # the window was closed meanwhile

        threading.Thread(target=work, daemon=True).start()

    def _pb_rec_show(self, stream, days, info):
        cam = self._pb_selected()
        if not cam or cam["stream"] != stream or self.pb_box is None:
            return                            # moved on meanwhile
        n = info["count"]
        held = (f"{fmt_size(info['bytes'])} saved, from {info['oldest']:%d %b %H:%M}"
                if n else "")
        if days and info["active"]:
            text, color = f"● Recording   ·   {held}", OK
        elif days and n:
            text, color = (f"Not recording right now (last {info['newest']:%d %b %H:%M}). "
                           f"Check the camera.   ·   {held}"), WARN
        elif days:
            text, color = "Starting… nothing on disk yet.", WARN
        elif n:
            text, color = f"Not recording   ·   {held}", MUTED
        else:
            text, color = "Not recording. Choose how many days to keep, then Save.", MUTED
        try:
            self.pb_rec_info.configure(text=text, fg=color)
        except tk.TclError:
            pass

    def pb_save_recording(self):
        """Save RECORD ON THIS PC for the camera picked: start, change or stop
        its recorder. The live stream carries on untouched throughout."""
        cam = self._pb_selected()
        if not cam or self.busy:
            return
        if not is_admin():
            messagebox.showwarning(
                "Administrator needed",
                "Changing recording needs administrator rights.\n\n"
                "Close Live Walla, right-click it and choose “Run as administrator”.")
            return
        days = keep_days_of(self.pb_keep.get())
        root, stream = self._save_root(), cam["stream"]
        wipe = False
        if not days:
            info = recording_summary(rec_folder(root, stream))
            if info["count"]:
                wipe = messagebox.askyesnocancel(
                    "Stop recording",
                    f"Stop recording {cam['name']}?\n\n"
                    f"Also delete the {fmt_size(info['bytes'])} already recorded?\n"
                    "Yes deletes them, No keeps them.")
                if wipe is None:
                    return
        self.pb_stop()                        # it may be playing one of those files
        self._lock(True)
        self.pb_keep_btn.set_enabled(False)
        self.pb_rec_info.configure(text="Saving…", fg=GOLD)
        self.status("Changing recording…", GOLD)

        def work():
            if days:
                ok = self.start_recording(root, stream, cam["name"], cam["url"], days)
            else:
                self.stop_recording(root, stream, wipe)
                ok = True
            try:
                self.after(0, lambda: finish(ok))
            except (RuntimeError, tk.TclError):
                pass

        def finish(ok):
            self._lock(False)
            self.pb_keep_btn.set_enabled(True)
            if not ok:
                self.status("Recording not changed. See the Activity log.", BAD)
            else:
                self.status(f"{cam['name']}: " + (f"recording, keeping {keep_label(days)}"
                                                  if days else "not recording"), OK)
            self._pb_rec_refresh()
            if days and ok:                   # by now the first file has begun
                self.after(8000, self._pb_rec_refresh)

        threading.Thread(target=work, daemon=True).start()

    def playback_position(self):
        """Where playback is now (a datetime), or None if nothing is playing.

        TIMELINE: read this to draw the playback cursor.
        """
        s = self.pb_s
        if s is not None:
            return s.start + timedelta(seconds=s.decoded / PB_FPS)
        return self.pb_paused_at

    def _pb_tick(self, s):
        if self.pb_s is not s:
            return                            # stopped, or replaced
        frame, s.frame = s.frame, None
        if frame:
            try:
                self.pb_img.configure(data=frame, format="PPM")
            except tk.TclError:
                return
            s.frames += 1
            if s.frames == 1:
                self.pb_view.configure(image=self.pb_img, text="")
                self._pb_badge("▶ PLAYING", OK)
        self._pb_update_pos()

        now = time.monotonic()
        if (s.ended
                or (s.frames == 0 and now - s.started > PB_CONNECT_S)
                or (s.frames and now - s.last > PV_STALL_S)):
            self._pb_ended(s)
            return
        self.after(PV_TICK_MS, lambda: self._pb_tick(s))

    def _pb_ended(self, s):
        s.kill()
        self.pb_s = None
        if getattr(s, "path", None):          # a recording on this PC
            self._pb_local_ended(s)
            return
        pos = s.start + timedelta(seconds=s.decoded / PB_FPS)
        if s.frames >= PB_FPS * 2:
            # The hour we asked for ran out, or the recorder paused: carry on.
            self.playback_seek(pos, s.cam, _cont=True)
            return

        self._pb_set_fields(pos)
        out = "\n".join(s.tail)
        low = out.lower()
        if s.frames or s.cont:
            self._pb_badge("ENDED", MUTED)
            self._pb_show_text(f"No more recording after {pos:%d %b %Y, %H:%M:%S}.")
        elif "401" in out:
            self._pb_badge("WRONG PASSWORD", BAD)
            self._pb_show_text("Wrong username or password.")
        elif "invalid data found" in low:
            # Seen on a real camera: it drops the connection as soon as it is
            # asked for playback, before even checking the login.
            self._pb_badge("NO PLAYBACK", BAD)
            self._pb_show_text("This device refused playback. It may be a camera with no "
                               "storage of its own; recordings are usually on the DVR/NVR.")
        elif not out.strip() or any(k in low for k in (
                "refused", "timed out", "unreachable", "no route", "error number -138")):
            self._pb_badge("NO RESPONSE", BAD)
            self._pb_show_text("The recorder did not respond. Check that it is on "
                               "and on this network.")
        else:
            self._pb_badge("NO RECORDING", BAD)
            self._pb_show_text(f"No recording found at {s.start:%d %b %Y, %H:%M:%S}.\n"
                               "Try another time. (A few recorders can't play back "
                               "over the network.)")
        self._pb_update_pos()

    def pb_pause(self):
        if self.pb_s:                         # pause: keep the picture, remember where
            pos = self.playback_position()
            self._pb_kill()
            self.pb_paused_at = pos
            self._pb_set_fields(pos)
            self.pb_btn_pause.set_text("Resume")
            self._pb_badge("❚❚ PAUSED", WARN)
            self._pb_update_pos()
        elif self.pb_paused_at:               # resume
            self.playback_seek(self.pb_paused_at)

    def pb_jump(self, secs):
        pos = self.playback_position() or self._pb_fields_time()
        if pos is not None:
            self.playback_seek(pos + timedelta(seconds=secs))

    def pb_stop(self):
        pos = self.playback_position()
        self._pb_kill()
        self.pb_paused_at = None
        if self.pb_box is None:
            return
        if pos:
            self._pb_set_fields(pos)
        self.pb_btn_pause.set_text("Pause")
        self._pb_badge("", MUTED)
        self._pb_show_text("Stopped. Press Play to carry on from the time above."
                           if pos else "Pick a camera and a time, then press Play.")
        self._pb_update_pos()

    def _pb_kill(self):
        s, self.pb_s = self.pb_s, None
        if s:
            s.kill()

    def _pb_update_pos(self):
        pos = self.playback_position()
        text = f"{pos:%d %b %Y    %H:%M:%S}" if pos else ""
        if self.pb_pos.cget("text") != text:
            self.pb_pos.configure(text=text)

    def _pb_show_text(self, text):
        self.pb_view.configure(image="", text=text)

    def _pb_badge(self, text, color):
        self.pb_badge.configure(text=text, fg=color)

    # ------------------------------------------------------------ helpers
    def refresh_dvrs(self):
        st, resp = self._api("GET", "/dvrs")
        if st == 200:
            self.dvrs = resp.get("data") or []
        return self.dvrs

    def _show_site_choice(self):
        """Fill the SITE list from self.dvrs, with the site last used chosen."""
        opts = ["+ New site"] + [f"{d['name']} — {d['location']}" for d in self.dvrs]
        self.in_site.configure(values=opts)
        for i, d in enumerate(self.dvrs):
            if d["id"] == self.last_dvr_id:
                self.in_site.set(opts[i + 1])
                break
        self._toggle_site()

    def _toggle_site(self):
        new = self.in_site.get().startswith("+")
        self.in_sitename.configure(state="normal" if new else "disabled")

    def _delivery(self):
        """Returns "local" or "push", detecting when the user hasn't chosen."""
        choice = self.in_deliver.get()
        if choice.startswith("Local"):
            return "local"
        if choice.startswith("Via"):
            return "push"

        self.log("Checking how this site connects…", "dim")
        mode = detect_connection()
        if mode == "push":
            self.log("This site has no address of its own — the stream will be "
                     "sent to the streaming server.", "warn")
            return "push"
        if mode == "local":
            self.log("This site is reachable — video will be served from this PC.", "ok")
            return "local"
        self.log("Could not tell how this site connects; serving from this PC. "
                 "If viewers outside cannot see it, choose the streaming server.", "warn")
        return "local"

    def _stream_type(self):
        return "main" if self.in_qual.get().lower().startswith("main") else "sub"

    def _rtsp(self):
        return rtsp_url(self.in_brand.get(), self.in_ip.get().strip(),
                        self.in_user.get().strip(), self.in_pwd.get(),
                        self.in_chan.get().strip() or "1", self._stream_type())

    def _details_changed(self):
        """Camera details were edited: forget the test, drop a stale preview."""
        if self.pv and self.pv.url == self._rtsp():
            return            # e.g. just tabbing through; still the camera on screen
        self.codec = None
        if self.pv:
            self.stop_preview("Camera details changed.\n"
                              "Press “Test camera” to see this one.")

    def _lock(self, on):
        self.busy = on
        self.btn_go.set_enabled(not on)
        self.btn_test.set_enabled(not on)
        if hasattr(self, 'btn_prereq'):
            self.btn_prereq.set_enabled(not on)

    def install_prereqs(self):
        """Manually trigger automated installation and setup of FFmpeg and IIS."""
        if self.busy:
            return
        self._lock(True)
        self.status("Installing FFmpeg & IIS…", GOLD)
        self.log("Starting automated setup for FFmpeg and IIS (Port 8080)…", "dim")

        def work():
            root = self.in_root.get().strip().rstrip("\\")
            os.makedirs(root, exist_ok=True)

            ff_ok = self.ensure_ffmpeg()
            self.write_web_config(root)
            iis_ok = self.ensure_iis(root)

            self._check_env()
            if ff_ok and iis_ok:
                self.log("✔ FFmpeg and IIS successfully configured on port 8080!", "ok")
                self.after(0, lambda: self.status("FFmpeg & IIS Ready", OK))
            else:
                self.log("✖ Prerequisite setup incomplete. Check log output.", "bad")
                self.after(0, lambda: self.status("Setup Incomplete", BAD))

            self.after(0, lambda: self._lock(False))

        threading.Thread(target=work, daemon=True).start()

    def _check_env(self):
        self.ffmpeg = find_ffmpeg()
        iis = self._iis_present()
        bits = [f"ffmpeg {'ok' if self.ffmpeg else 'missing'}",
                f"IIS {'ok' if iis else 'missing'}",
                f"admin {'yes' if is_admin() else 'no'}"]
        self.after(0, lambda: self.env_lbl.configure(text="   ·   ".join(bits)))
        self.log("Ready. Fill in the camera and press “Set up and start”.", "dim")
        if not self.ffmpeg:
            self.log("ffmpeg is missing — it will be installed for you.", "warn")
        if not iis:
            self.log("IIS is missing — it will be installed for you.", "warn")
        if not is_admin():
            self.log("Not running as administrator: installing may be blocked.", "warn")

    # ------------------------------------------------------- network scan
    def scan_network(self):
        if self.busy:
            return
        self.log("Scanning the network for cameras…", "dim")
        self.status("Scanning…", GOLD)

        def work():
            prefix = ".".join(local_ip().split(".")[:3])
            found, lock = [], threading.Lock()

            def probe(n):
                ip = f"{prefix}.{n}"
                s = socket.socket()
                s.settimeout(0.4)
                try:
                    if s.connect_ex((ip, 554)) == 0:
                        with lock:
                            found.append(ip)
                except Exception:
                    pass
                finally:
                    s.close()

            ts = [threading.Thread(target=probe, args=(i,), daemon=True)
                  for i in range(1, 255)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()

            if found:
                found.sort(key=lambda x: int(x.split(".")[-1]))
                self.log(f"Found {len(found)} camera device(s):", "ok")
                for ip in found:
                    self.log(f"   {ip}", "dim")
                self.after(0, lambda: (self.in_ip.delete(0, "end"),
                                       self.in_ip.insert(0, found[0])))
                self.after(0, lambda: self.status(f"{len(found)} found", OK))
            else:
                self.log("No cameras found. Check cabling, or type the IP in.", "warn")
                self.after(0, lambda: self.status("Nothing found", WARN))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------ prerequisites
    def _iis_present(self):
        rc, out = run(["sc", "query", "W3SVC"], timeout=15)
        return "RUNNING" in out or "STOPPED" in out

    def ensure_ffmpeg(self):
        self.ffmpeg = find_ffmpeg()
        if self.ffmpeg:
            self.log("✔ ffmpeg ready", "ok")
            return True

        self.log("Installing ffmpeg…", "dim")
        rc, _ = run(["winget", "--version"], timeout=20)
        if rc != 0:
            self.log("✖ Cannot install automatically on this PC.", "bad")
            self.after(0, lambda: messagebox.showwarning(
                "Install ffmpeg",
                "ffmpeg could not be installed automatically.\n\n"
                "I'll open the download page. Extract it to C:\\ffmpeg,\n"
                "then reopen this app."))
            webbrowser.open(FFMPEG_HELP)
            return False

        run(["winget", "install", "--id", "Gyan.FFmpeg", "-e",
             "--accept-source-agreements", "--accept-package-agreements"])
        refresh_path()
        self.ffmpeg = find_ffmpeg()
        if self.ffmpeg:
            self.log("✔ ffmpeg installed", "ok")
            return True
        self.log("✖ ffmpeg install did not finish — try running as administrator.", "bad")
        return False

    def write_web_config(self, root):
        """Lets the website fetch video from this PC, and stops caching."""
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!-- Written by NORIS Camera Setup. Safe to leave in place. -->\n'
            '<configuration>\n'
            '    <system.webServer>\n'
            '        <httpProtocol>\n'
            '            <customHeaders>\n'
            '                <add name="Access-Control-Allow-Origin" value="*" />\n'
            '                <add name="Access-Control-Allow-Methods" value="GET, OPTIONS" />\n'
            '                <add name="Access-Control-Allow-Headers" value="Range, Origin, Accept, Content-Type" />\n'
            '                <add name="Access-Control-Expose-Headers" value="Content-Length, Content-Range" />\n'
            '            </customHeaders>\n'
            '        </httpProtocol>\n'
            '        <staticContent>\n'
            '            <remove fileExtension=".m3u8" />\n'
            '            <mimeMap fileExtension=".m3u8" mimeType="application/vnd.apple.mpegurl" />\n'
            '            <remove fileExtension=".ts" />\n'
            '            <mimeMap fileExtension=".ts" mimeType="video/mp2t" />\n'
            '            <clientCache cacheControlMode="DisableCache" />\n'
            '        </staticContent>\n'
            '        <directoryBrowse enabled="false" />\n'
            '    </system.webServer>\n'
            '</configuration>\n'
        )
        try:
            with open(os.path.join(root, "web.config"), "w", encoding="utf-8") as fh:
                fh.write(xml)
            self.log("✔ Browser access configured", "ok")
        except Exception as e:
            self.log(f"… Could not write web.config: {e}", "warn")

    def write_stop_script(self, root):
        try:
            with open(os.path.join(root, "stop_all_cameras.bat"), "w", newline="") as fh:
                fh.write(
                    "@echo off\r\n"
                    "title Live Walla - Stop all cameras\r\n"
                    "echo Stopping every camera on this PC...\r\n"
                    "taskkill /F /IM ffmpeg.exe >nul 2>&1\r\n"
                    "if errorlevel 1 (echo None were running.) else (echo Stopped.)\r\n"
                    "echo.\r\n"
                    "echo They start again after a restart.\r\n"
                    "pause\r\n"
                )
        except Exception:
            pass

    def ensure_iis(self, root):
        if not self._iis_present():
            self.log("Installing IIS — this takes a few minutes…", "dim")
            if not is_admin():
                self.log("✖ Administrator rights are needed to install IIS.", "bad")
                return False
            for feat in ("IIS-WebServerRole", "IIS-WebServer",
                         "IIS-CommonHttpFeatures", "IIS-StaticContent",
                         "IIS-ManagementConsole"):
                run(["dism", "/online", "/enable-feature",
                     f"/featurename:{feat}", "/all", "/norestart"], timeout=900)
            if not self._iis_present():
                self.log("✖ IIS did not install. Enable it via Windows Features.", "bad")
                return False
            self.log("✔ IIS installed", "ok")
        else:
            self.log("✔ IIS ready", "ok")

        appcmd = os.path.expandvars(r"%SystemRoot%\system32\inetsrv\appcmd.exe")
        if not os.path.isfile(appcmd):
            self.log("… IIS tools not found; skipping site setup.", "warn")
            return True

        rc, out = run([appcmd, "list", "site", IIS_SITE], timeout=30)
        if IIS_SITE not in out:
            run([appcmd, "add", "site", f"/name:{IIS_SITE}",
                 f"/bindings:http/*:{IIS_PORT}:", f"/physicalPath:{root}"], timeout=60)
            self.log(f"✔ Website created on port {IIS_PORT}", "ok")
        else:
            run([appcmd, "set", "vdir", f"{IIS_SITE}/",
                 f"/physicalPath:{root}"], timeout=30)
            self.log(f"✔ Website ready on port {IIS_PORT}", "ok")

        for ext, mime in ((".m3u8", "application/vnd.apple.mpegurl"), (".ts", "video/mp2t")):
            run([appcmd, "set", "config", "/section:staticContent",
                 f"/-[fileExtension='{ext}']"], timeout=30)
            run([appcmd, "set", "config", "/section:staticContent",
                 f"/+[fileExtension='{ext}',mimeType='{mime}']"], timeout=30)

        for old in (f"NORIS CCTV {IIS_PORT}", f"Live Walla {IIS_PORT}"):
            run(["netsh", "advfirewall", "firewall", "delete", "rule",
                 f"name={old}"], timeout=30)
        run(["netsh", "advfirewall", "firewall", "add", "rule",
             f"name=Live Walla {IIS_PORT}", "dir=in", "action=allow",
             "protocol=TCP", f"localport={IIS_PORT}"], timeout=30)
        self.log("✔ Firewall opened", "ok")
        return True

    def enable_autostart(self, stream_name, bat):
        """Bring the camera back by itself after a restart."""
        task = f"NORIS_{stream_name}"
        vbs = os.path.splitext(bat)[0] + ".vbs"
        launch = vbs if os.path.isfile(vbs) else bat
        startup = os.path.join(os.environ.get("APPDATA", ""),
                               r"Microsoft\Windows\Start Menu\Programs\Startup")
        stub = os.path.join(startup, f"{stream_name}.bat")

        if is_admin():
            if os.path.isfile(stub):
                try:
                    os.remove(stub)
                except OSError:
                    pass
            run(["schtasks", "/delete", "/tn", task, "/f"], timeout=30)
            rc, _ = run(["schtasks", "/create", "/tn", task, "/tr", f'"{bat}"',
                         "/sc", "onstart", "/rl", "highest", "/ru", "SYSTEM", "/f"],
                        timeout=60)
            if rc == 0:
                self.log("✔ Starts automatically at boot", "ok")
                return True
            self.log("… Boot task refused; using login startup instead", "warn")

        run(["schtasks", "/delete", "/tn", task, "/f"], timeout=30)
        try:
            os.makedirs(startup, exist_ok=True)
            with open(stub, "w", newline="") as fh:
                fh.write("@echo off\r\n")
                if launch.lower().endswith(".vbs"):
                    fh.write(f'wscript.exe "{launch}"\r\n')
                else:
                    fh.write(f'start "" "{launch}"\r\n')
            self.log("✔ Starts automatically when you log in", "ok")
            return True
        except Exception as e:
            self.log(f"… Could not set automatic start: {e}", "warn")
            return False

    def disable_autostart(self, name):
        """Undo enable_autostart(name, …)."""
        run(["schtasks", "/delete", "/tn", f"NORIS_{name}", "/f"], timeout=30)
        try:
            os.remove(os.path.join(os.environ.get("APPDATA", ""),
                                   r"Microsoft\Windows\Start Menu\Programs\Startup",
                                   f"{name}.bat"))
        except OSError:
            pass

    # ------------------------------------------------ recording on this PC
    def write_rec_web_config(self, folder):
        """IIS serves the SAVE TO folder, so refuse every file under
        recordings: they stay on this PC and are never on the web."""
        try:
            with open(os.path.join(folder, "web.config"), "w", encoding="utf-8") as fh:
                fh.write(
                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<!-- Written by Live Walla. Recordings stay on this PC: '
                    'nothing in this folder is served. -->\n'
                    '<configuration>\n'
                    '    <system.webServer>\n'
                    '        <security>\n'
                    '            <requestFiltering>\n'
                    '                <fileExtensions allowUnlisted="false" />\n'
                    '            </requestFiltering>\n'
                    '        </security>\n'
                    '    </system.webServer>\n'
                    '</configuration>\n'
                )
        except OSError as e:
            self.log(f"… Could not write {folder}\\web.config: {e}", "warn")

    def start_recording(self, root, stream, cam_name, url, days):
        """Record a camera on this PC, keeping `days` days, in place of any
        recorder it had. The live stream is not touched. Runs in a worker
        thread; returns True once recording has been started."""
        stop_recorder(stream)
        folder = rec_folder(root, stream)
        ff = self.ffmpeg or find_ffmpeg() or "ffmpeg"
        ff = shutil.which(ff) or ff           # full path: found even at boot
        bat = rec_script(root, stream)
        vbs = os.path.splitext(bat)[0] + ".vbs"
        try:
            os.makedirs(folder, exist_ok=True)
            self.write_rec_web_config(os.path.join(root, REC_DIR))
            with open(bat, "w", newline="", errors="replace") as fh:
                fh.write(recorder_script(ff, url, root, stream, cam_name, days,
                                         old_ffmpeg=(ffmpeg_major(ff) or 99) < 5))
            with open(vbs, "w", newline="", errors="replace") as fh:
                fh.write("' Live Walla - records the camera quietly\r\n")
                fh.write(f'CreateObject("WScript.Shell").Run """{bat}""", 0, False\r\n')
        except OSError as e:
            self.log(f"✖ Could not set up recording: {e}", "bad")
            return False
        self.log("✔ Recording script written", "ok")
        self.enable_autostart(f"REC_{stream}", bat)
        try:
            subprocess.Popen(["wscript.exe", vbs], creationflags=NO_WINDOW)
        except OSError as e:
            self.log(f"… Start recording by hand: {bat}  ({e})", "warn")
            return False
        self.log(f"✔ Recording on this PC, keeping {keep_label(days)}", "ok")
        self.log(f"   {folder}", "dim")
        return True

    def stop_recording(self, root, stream, delete_files=False):
        """Stop recording a camera. What it recorded stays unless delete_files."""
        stop_recorder(stream)
        self.disable_autostart(f"REC_{stream}")
        bat = rec_script(root, stream)
        for path in (bat, os.path.splitext(bat)[0] + ".vbs"):
            try:
                os.remove(path)
            except OSError:
                pass
        if delete_files:
            shutil.rmtree(rec_folder(root, stream), ignore_errors=True)
            self.log("✔ Recording stopped and its recordings deleted", "ok")
        else:
            self.log("✔ Recording stopped. Recordings already made are kept.", "ok")

    # ------------------------------------------- camera test + live preview
    def test_camera(self):
        """Show the camera's live picture. A picture arriving is the test."""
        if self.busy:
            return
        if self.pv:                           # the button reads "Stop preview"
            self.stop_preview("Preview stopped.")
            return
        if not self.in_ip.get().strip():
            messagebox.showwarning("Missing details",
                                   "Please enter the camera's IP address.")
            return
        if not self.ensure_ffmpeg():
            return
        self.status("Testing the camera…", GOLD)
        self.log("Testing the camera…", "dim")
        self.pv_retries = 0
        self.start_preview()

    def start_preview(self, url=None, reconnect=False):
        self._pv_kill()
        url = url or self._rtsp()
        w = max(160, self.pv_box.winfo_width()) // 2 * 2
        h = max(90, self.pv_box.winfo_height()) // 2 * 2
        try:
            s = open_preview(self.ffmpeg, url, w, h)
        except OSError as e:
            self.log(f"✖ Could not start the preview: {e}", "bad")
            self.status("Preview failed", BAD)
            return
        s.reconnect = reconnect
        self.pv = s

        same_size = self.pv_img is not None and \
            (self.pv_img.width(), self.pv_img.height()) == (w, h)
        if not same_size:
            self.pv_img = tk.PhotoImage(width=w, height=h)
        if not (reconnect and same_size):     # a reconnect keeps the last picture
            self._pv_show_text("Connecting to the camera…")
        self._pv_badge("RECONNECTING…" if reconnect else "CONNECTING…", WARN if reconnect else GOLD)
        self.btn_test.set_text("Stop preview")
        self.after(PV_TICK_MS, lambda: self._pv_tick(s))

    def stop_preview(self, text="Press “Test camera” to see the live picture here."):
        self._pv_kill()
        if self.pv_box:
            self._pv_show_text(text)
            self._pv_badge("", MUTED)
            self.btn_test.set_text("Test camera")

    def _pv_kill(self):
        s, self.pv = self.pv, None
        if s:
            s.kill()

    def _pv_tick(self, s):
        """Paint the newest frame, and notice when the picture stops."""
        if self.pv is not s:
            return                            # stopped, or replaced by a newer one
        frame, s.frame = s.frame, None
        if frame:
            try:
                self.pv_img.configure(data=frame, format="PPM")
                s.frames += 1
                if s.frames == 1:
                    self._pv_on_live(s)
            except tk.TclError:
                pass

        now = time.monotonic()
        if (s.ended
                or (s.frames == 0 and now - s.started > PV_CONNECT_S)
                or (s.frames and now - s.last > PV_STALL_S)):
            self._pv_on_lost(s)
            return
        self.after(PV_TICK_MS, lambda: self._pv_tick(s))

    def _pv_on_live(self, s):
        self.pv_retries = 0
        self.pv_view.configure(image=self.pv_img, text="")
        codec, res = s.info or ("", "")
        detail = f"   {codec.upper()} · {res.replace('x', '×')}" if s.info else ""
        self._pv_badge("● LIVE" + detail, OK)
        if s.reconnect:
            self.log("✔ Picture is back", "ok")
            return
        if codec:
            self.codec = codec
        self.log(f"✔ Camera works — {codec.upper()} {res}".rstrip(), "ok")
        self.status("Camera OK · live preview", OK)

    def _pv_on_lost(self, s):
        s.kill()
        was_working = s.frames > 0 or s.reconnect
        if was_working and self.pv_retries < PV_RETRIES:
            # A picture that was working dropped: try again shortly, keeping
            # the last frame on screen meanwhile.
            self.pv_retries += 1
            self._pv_badge(f"RECONNECTING… ({self.pv_retries}/{PV_RETRIES})", WARN)
            if self.pv_retries == 1:
                self.log("… Lost the picture, reconnecting", "warn")
            self.after(3000, lambda: self._pv_retry(s))
            return

        if was_working:
            short, msg = "Picture lost", "Lost the picture from the camera."
        else:
            short, msg = camera_problem("\n".join(s.tail))
            self.codec = None
        self.log(f"✖ {msg}", "bad")
        self.status(short, BAD)
        self.stop_preview(f"{msg}\nPress “Test camera” to try again.")

    def _pv_retry(self, s):
        if self.pv is s:                      # not stopped while we waited
            self.start_preview(s.url, reconnect=True)

    def _pv_show_text(self, text):
        self.pv_view.configure(image="", text=text)

    def _pv_badge(self, text, color):
        self.pv_badge.configure(text=text, fg=color)

    def _pv_fit(self, e):
        """Keep the picture area 16:9 to the column, capped so the activity
        log keeps room. A running preview keeps its size until restarted."""
        if self.pv_box is None:
            return
        w = e.width - 2                       # inside the card's border
        h = max(120, min(w * 9 // 16, int(e.height * 0.42)))
        if abs(int(self.pv_box.cget("height")) - h) > 2:
            self.pv_box.configure(height=h)
        self.pv_view.configure(wraplength=max(200, w - 40))

    # ------------------------------------------------------------ the run
    def start_wizard(self):
        if self.busy:
            return
        if not self.in_camname.get().strip() or not self.in_ip.get().strip():
            messagebox.showwarning("Missing details",
                                   "Please enter a camera name and IP address.")
            return
        self._lock(True)
        threading.Thread(target=self._run_all, daemon=True).start()

    def _run_all(self):
        root = self.in_root.get().strip().rstrip("\\")
        ip = self.in_ip.get().strip()
        cam_name = self.in_camname.get().strip()
        brand = self.in_brand.get()
        chan = int(self.in_chan.get().strip() or "1")
        stype = self._stream_type()
        keep = keep_days_of(self.in_keep.get())

        def done(msg, color):
            self.after(0, lambda: (self.status(msg, color), self._lock(False)))

        self.log("", "dim")
        self.log("──── Setting up ────", "dim")
        self.after(0, lambda: self.status("Working…", GOLD))

        if not self.ensure_ffmpeg():
            return done("ffmpeg missing", BAD)

        mode = self._delivery()

        os.makedirs(root, exist_ok=True)
        if mode == "local":
            # Only a locally served site needs a web server.
            self.write_web_config(root)
            self.ensure_iis(root)

        # Check the camera before touching the website.
        if self.codec is None:
            self.log("Checking the camera…", "dim")
            rc, out = run([self.ffmpeg, "-rtsp_transport", "tcp", "-i", self._rtsp(),
                           "-t", "3", "-f", "null", "-"], timeout=40)
            m = re.search(r"Video:\s*(\w+)", out)
            if not m:
                if "401" in out:
                    why, hint = ("The username or password is wrong.",
                                 "Passwords are case-sensitive and often contain symbols.")
                elif "404" in out:
                    why, hint = ("That channel doesn't exist on this device.",
                                 "Try a different channel number.")
                elif "timed out" in out.lower() or "refused" in out.lower():
                    why, hint = ("The camera did not respond.",
                                 "Check the IP, and that the camera is powered on.")
                else:
                    why, hint = ("Could not read video from the camera.",
                                 "Check the IP, username, password and channel.")
                self.log(f"✖ {why}", "bad")
                self.log("  Nothing was changed.", "dim")
                self.after(0, lambda: messagebox.showerror("Camera not reachable",
                                                           f"{why}\n\n{hint}"))
                return done("Camera not reachable", BAD)
            self.codec = m.group(1).lower()
            self.log(f"✔ Camera works — {self.codec.upper()}", "ok")

        # --- site ---
        if self.in_site.get().startswith("+"):
            site_name = self.in_sitename.get().strip() or "Site 1"
            if mode == "push":
                pub, port, scheme = "stream.norissolutions.com:8080", PUSH_HLS, "https"
            else:
                pub, port, scheme = local_ip(), IIS_PORT, "http"
            st, resp = self._api("POST", "/dvrs", {
                "name": f"{site_name} recorder", "brand": brand, "location": site_name,
                "public_ip": pub, "local_ip": ip, "rtsp_port": 554,
                "http_port": port, "site_scheme": scheme,
                "username": self.in_user.get().strip(), "password": self.in_pwd.get(),
                "channels": 16,
            })
            if st not in (200, 201):
                why, hint = website_problem(st, resp)
                self.log(f"✖ Could not create the site: {why}", "bad")
                self.after(0, lambda: messagebox.showerror(
                    "Site not created", f"Could not create the site “{site_name}”.\n\n"
                                        f"{why}\n\n{hint}"))
                return done("Site not created", BAD)
            dvr_id = (resp.get("data") or {}).get("id")
            self.log(f"✔ Site “{site_name}” created", "ok")
            # The site exists now. If the camera step below fails, trying
            # again must use this site, not create a second one.
            self.last_dvr_id = dvr_id
            self.refresh_dvrs()
            self.after(0, self._show_site_choice)
        else:
            idx = list(self.in_site["values"]).index(self.in_site.get()) - 1
            dvr = self.dvrs[idx]
            dvr_id, site_name = dvr["id"], dvr["location"]
            self.log(f"✔ Using site “{site_name}”", "ok")

            # Keep the recorder's address in step with how we are delivering.
            want = (("stream.norissolutions.com:8080", PUSH_HLS, "https") if mode == "push"
                    else (local_ip(), IIS_PORT, "http"))
            have = (dvr.get("public_ip"), int(dvr.get("http_port") or 0),
                    dvr.get("site_scheme"))
            if have != want:
                st, resp = self._api("PUT", f"/dvrs/{dvr_id}", {
                    "name": dvr["name"], "brand": dvr["brand"], "location": site_name,
                    "public_ip": want[0], "local_ip": dvr.get("local_ip") or ip,
                    "rtsp_port": dvr.get("rtsp_port") or 554,
                    "http_port": want[1], "site_scheme": want[2],
                    "username": dvr.get("username") or "admin",
                    "channels": dvr.get("channels") or 16,
                })
                if st == 200:
                    self.log(f"✔ Site address updated to {want[2]}://{want[0]}:{want[1]}", "ok")
                else:
                    self.log(f"… Could not update the site's address: "
                             f"{website_problem(st, resp)[0]}", "warn")

        # --- camera ---
        st, resp = self._api("POST", "/cameras", {
            "dvr_id": dvr_id, "camera_ip": ip, "name": cam_name,
            "channel_no": chan, "stream_type": stype, "location": site_name,
        })
        if st not in (200, 201):
            msg = resp.get("message") or "Unknown error"
            low = msg.lower()
            if st in (0, 401, 403):
                hint = "\n\n".join(website_problem(st, resp))
            elif "called" in low or "name" in low:
                hint = f"You already have a camera named “{cam_name}”."
            elif "address" in low:
                hint = f"A camera at {ip} is already set up."
            elif "channel" in low:
                hint = f"Channel {chan} is already used on this site."
            else:
                hint = msg
            self.log(f"✖ {msg}", "bad")
            self.after(0, lambda: messagebox.showerror("Camera not added", hint))
            return done("Camera not added", BAD)

        stream_name = (resp.get("data") or {}).get("stream_name") or "cam1"
        self.log(f"✔ Added to the website as “{stream_name}”", "ok")
        self.last_dvr_id, self.last_channel = dvr_id, chan

        # --- folder, script, launcher ---
        folder = os.path.join(root, stream_name)
        os.makedirs(folder, exist_ok=True)
        logs = os.path.join(root, "logs")
        os.makedirs(logs, exist_ok=True)
        logfile = os.path.join(logs, f"{stream_name}.log")

        # Smoothness settings, in order of importance:
        #
        #  scale to 720p  - 1080p is far more than monitoring needs and is the
        #                   main cause of jerky playback: it strains the encoder
        #                   here and the browser at the other end, especially
        #                   with several cameras on screen at once.
        #  capped bitrate - a steady 2 Mbit/s delivers evenly. Left uncapped the
        #                   rate swings with movement, and the spikes arrive late.
        #  -g 50          - a keyframe every 2 s, exactly matching the segment
        #                   length, so no segment starts mid-picture.
        #  -bf 0          - no B-frames, so nothing needs reordering.
        vcodec = ("-vf scale=-2:720 "
                  "-c:v libx264 -preset veryfast -tune zerolatency -bf 0 "
                  "-b:v 2000k -maxrate 2000k -bufsize 4000k "
                  "-g 50 -keyint_min 50 -sc_threshold 0")

        # Give up on a connection that stops answering, so the script's loop
        # reconnects instead of waiting for ever. Without this, a network
        # change or drop leaves ffmpeg hung and the camera off-line until
        # someone restarts it. (-stimeout before ffmpeg 5.0, as for recording.)
        ff = self.ffmpeg or find_ffmpeg() or "ffmpeg"
        old_ffmpeg = (ffmpeg_major(ff) or 99) < 5
        rtsp_in = (f'-rtsp_transport tcp {"-stimeout" if old_ffmpeg else "-timeout"} '
                   f'15000000 -fflags +genpts -i "{self._rtsp()}"')

        if mode == "push":
            # Send the stream out to the streaming server. This is an outgoing
            # connection, so it works from sites that nothing can reach into.
            # -rw_timeout: the same give-up for the connection to the server.
            cmd = (f'{rtsp_in} -map 0:v:0 {vcodec} -an -rw_timeout 15000000 '
                   f'-f flv rtmp://{PUSH_HOST}:{PUSH_RTMP}/{stream_name}')
            watch = f"https://{PUSH_HOST}:{PUSH_HLS}/{stream_name}/index.m3u8"
        else:
            cmd = (f'{rtsp_in} -map 0:v:0 {vcodec} -an -f hls -hls_time 2 -hls_list_size 10 '
                   f'-hls_delete_threshold 6 '
                   f'-hls_flags delete_segments+append_list+omit_endlist+independent_segments '
                   f'"{folder}\\index.m3u8"')
            watch = f"http://localhost:{IIS_PORT}/{stream_name}/index.m3u8"

        bat = os.path.join(root, f"start_{stream_name}.bat")
        # "%" starts a parameter inside a .bat, so an encoded password like
        # Admin.123%24 would arrive as Admin.1234. Doubling gives a literal %.
        find = "".join(f"{line}\r\n" for line in ffmpeg_bat_lines(ff))
        with open(bat, "w", newline="") as fh:
            fh.write(
                "@echo off\r\n"
                f"title NORIS - {cam_name}\r\n"
                + find +
                f'if not exist "{folder}" mkdir "{folder}"\r\n'
                f'if not exist "{logs}" mkdir "{logs}"\r\n'
                ":loop\r\n"
                f'echo [%date% %time%] starting {stream_name} > "{logfile}"\r\n'
                f'"%FFMPEG%" {cmd.replace("%", "%%")} >> "{logfile}" 2>&1\r\n'
                f'echo [%date% %time%] stopped - retrying in 5s >> "{logfile}"\r\n'
                "timeout /t 5 /nobreak >nul\r\n"
                "goto loop\r\n"
            )
        self.log("✔ Start script written", "ok")

        vbs = os.path.join(root, f"start_{stream_name}.vbs")
        try:
            with open(vbs, "w", newline="") as fh:
                fh.write("' Live Walla - runs the camera quietly\r\n")
                fh.write(f'CreateObject("WScript.Shell").Run """{bat}""", 0, False\r\n')
        except Exception:
            vbs = None

        self.write_stop_script(root)
        self.enable_autostart(stream_name, bat)

        try:
            if vbs:
                subprocess.Popen(["wscript.exe", vbs], creationflags=NO_WINDOW)
            else:
                subprocess.Popen(["cmd", "/c", "start", "", bat], shell=True)
            where = ("sent to the streaming server" if mode == "push"
                     else "served from this PC")
            self.log(f"✔ Streaming — {where}", "ok")
        except Exception as e:
            self.log(f"… Start it by hand: {bat}  ({e})", "warn")

        self.added.append({"name": cam_name, "url": watch})
        self.log(f"   {watch}", "dim")

        # --- recording for playback: its own ffmpeg, apart from the live one ---
        if keep:
            self.start_recording(root, stream_name, cam_name, self._rtsp(), keep)
        else:
            self.log("   Not recorded on this PC (RECORD is Off).", "dim")
        self.log("──── Done ────", "ok")

        self.after(0, self._ready_for_next)
        done(f"{cam_name} is live", OK)

    def _ready_for_next(self):
        """Clear just enough to type the next camera, keeping the site."""
        self._render_added()
        self.refresh_dvrs()
        self._show_site_choice()

        self.in_camname.delete(0, "end")
        self.in_chan.delete(0, "end")
        self.in_chan.insert(0, str(self.last_channel + 1))
        self.codec = None
        # The form now describes the next camera, so stop showing the last one.
        self.stop_preview("Camera added and streaming.\n"
                          "Press “Test camera” to preview the next one.")
        self.log("See every camera live on the “Live view” tab.", "dim")
        if self.tab == "preview":
            self._grid_refresh()
        elif self.tab == "playback":
            self._pb_load_cams()
        self.in_camname.focus_set()
        self.log("Ready for the next camera.", "dim")


if __name__ == "__main__":
    if os.name != "nt":
        print("This tool is for Windows.")
        sys.exit(1)
    app = SetupApp()
    try:
        app.mainloop()
    finally:
        app.stop_all_video()
