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

The animated login uses Pillow (python -m pip install Pillow).
The live preview uses ffmpeg, which decodes the camera and
hands raw frames to tkinter.

Installed with NorisVue-Setup.exe, it also keeps itself up to date.

Build the app, its installer and the update files (double-click build_installer.bat),
or only the app (build_exe.bat):
    python -m pip install pyinstaller pillow
    python -m PyInstaller NorisVue.spec
"""

import os
import re
import sys
import base64
import json
import math
import hashlib
import time
import queue
import shutil
import socket
import ctypes
import tempfile
import subprocess
import threading
import ipaddress
import itertools
import collections
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape as xml_escape, unescape as xml_unescape
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import tkinter.font as tkfont

# ---------------------------------------------------------------- settings
APP_TITLE    = "NorisVue Setup"
API_BASE     = "https://norisvue.com/backend"
SITE_URL     = "https://norisvue.com"
CREDIT       = "Designed & Developed by Hemanth"
COPYRIGHT    = "© 2026 Noris Solutions Pvt. Ltd. All Rights Reserved."
PRODUCT      = "NorisVue 1.0"
TAGLINE      = "Secure Video Surveillance Platform"
FFMPEG_HELP  = "https://www.gyan.dev/ffmpeg/builds/"
DEFAULT_ROOT = r"D:\LiveStreaming"
IIS_SITE     = "NorisCameraLive"
IIS_PORT     = 8080

# Streaming server, used when a site has no reachable address of its own.
PUSH_HOST    = "norisremote.com"   # MediaMTX on the norisremote.com VPS
PUSH_RTMP    = 1935      # the PC pushes here
PUSH_HLS     = 8888      # viewers watch from here (https)

# Automatic updates (see "automatic updates" below). build_installer.bat makes
# the files that go in UPDATE_URL and signs them with the private half of
# UPDATE_KEY, which is never part of this project.
UPDATE_URL     = "https://norisvue.com/downloads/"
UPDATE_FIRST_S = 60           # the first look, this long after opening
UPDATE_EVERY_S = 6 * 3600     # and then this often
UPDATE_MAX     = 300 * 1024 * 1024
UPDATE_KEY     = int("""
a735e5e885d8f4c845af8a855459e8efe16e7a015228400307f3504473650878df59edc822a1
96a18d7858f5631386b4a943430ca64590901d4ff457fe142a430cf30043a83f65796cdffeb6
f18453336ac5e7e864080e0c4a380483c2868d486be1c3f40d3fb8f5918839e342af64dae7d5
f35cb7b2876ce137f2d3dedd2eb5f24792d3d048dc3d6661ec98867d638c6895e9005b35028d
6ace0b0ebed0f0116211dfa2417bfff60eb6a4e6041e585f932f04732193b0717b6713884cd6
073d6e6c94b6d29cac1ae4223d78caa3401eeed7a688214d790ee862e4d05f9d809169813a32
905e4e484e5f374c550370397f297a0b007f041c8b9607cb8eec6a3ab891bbcd7679c7d3e1e2
bbc43907bf3c1820e6140b9b8d164765a50dd897d18c8cdb7492697167d012058d58669ae737
2ecffbc914e7edb310d572f2c6a53be650e2d629bb04fc9fe87efcf86a7a4d9c487ca3ec0f83
ad3090058ce9f7599fe9f9c8e3001d06c7e21fafd9874eda23a116c360f4f5e05d129706ec4d
b1c36679
""".replace("\n", ""), 16)

# ---------------------------------------------------------------- palette
# Deep navy with blue accents, matching the website's dark theme.
BG        = "#070d1d"   # window background
SIDEBAR   = "#0d1631"   # sidebar, title bars, status bar
PANEL     = "#111b37"   # cards
PANEL_2   = "#0a1229"   # input wells, log
LINE      = "#1f2b4f"   # borders
LINE_2    = "#2e3f6e"   # borders on hover
ACCENT    = "#38bdf8"   # sky blue: "working on it", links
ACCENT_D  = "#0ea5e9"
PRIMARY   = "#2563eb"   # main buttons, the brand mark
PRIMARY_H = "#3b7bf5"
ACTIVE    = "#1a2f6b"   # the chosen menu item, site or button
ACTIVE_H  = "#22397d"
ACTIVE_L  = "#3d63c4"   # its border
HEADING   = "#eef3fb"   # headings
TEXT      = "#d3ddee"
MUTED     = "#8291ad"
FAINT     = "#5a6782"
LABEL     = "#8ea3c8"   # small capital labels over fields
COUNT     = "#22d3ee"   # camera counts in the Sites list
OK        = "#2dd4bf"
WARN      = "#fbbf24"
BAD       = "#f87171"
LIVE      = "#ff4d5e"
VIDEO     = "#0d1735"   # picture area before video arrives
VIDEO_T   = "#b4c2dc"   # text shown on the picture area
CHIP      = "#0a1024"   # name, state and time chips over the picture
ART       = "#1b2a55"   # faint drawing on an empty picture area

def _windows_animates():
    """Whether Windows' "Animation effects" setting is on (Settings >
    Accessibility > Visual effects). With it off, everything changes at once."""
    try:
        on = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)
        return bool(on.value)
    except Exception:
        return True


ANIMATE      = _windows_animates()
ANIM_S       = 0.26 if ANIMATE else 0.001   # how long the menu highlight and pages glide
ANIM_STEP_MS = 15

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
#   <SAVE TO>\recordings\<stream>\index.csv                 what is kept, and when
#   <SAVE TO>\record_<stream>.bat                           the recorder
#
# Exactly the days chosen are kept, as a rolling window: with 1 day, a camera
# added at 9 pm keeps everything until 9 pm the next day, and from then on
# each file is deleted as soon as all of it is more than a day old, so its
# oldest footage goes first, 10 minutes at a time. index.csv lists every file
# kept, with when it starts and ends, rewritten after each clean-up. If the
# disk still runs low, the oldest recordings of any camera on this PC go
# first, as a DVR overwrites its oldest footage: recording never stops for
# want of space, playback always has the latest, and the live stream (which
# writes to the same disk) always has room.
REC_DIR         = "recordings"
REC_KEEP_DAYS   = (0, 1, 2, 3, 7, 15, 30)   # choices offered; 0 = not recorded
REC_DEFAULT     = 1
REC_SEGMENT_S   = 600     # a new file every 10 minutes, on the clock
REC_CLEAN_S     = 60      # how often old recordings are cleared out
REC_INDEX       = "index.csv"               # in each camera's recordings folder
REC_SCRIPT_MARK = "rem NorisVue recorder v2"   # in recorder scripts written so
REC_MIN_FREE_GB = 5       # below this free space, delete the oldest first
REC_LAG_S       = 30      # the newest seconds may not be on disk yet
REC_ACTIVE_S    = 90      # a file written this recently means "recording"

F_H1   = ("Segoe UI Semibold", 17)
F_H2   = ("Segoe UI Semibold", 11)
F_BODY = ("Segoe UI", 10)
F_SM   = ("Segoe UI", 9)
F_LBL  = ("Segoe UI Semibold", 8)
F_MONO = ("Consolas", 9)
F_NAV      = ("Segoe UI", 11)
F_NAV_ON   = ("Segoe UI Semibold", 11)
F_SITE     = ("Segoe UI", 10)
F_SITE_ON  = ("Segoe UI Semibold", 10)
F_NAME     = ("Segoe UI Semibold", 10)
F_CHIP     = ("Segoe UI Semibold", 8)
F_CHIP_B   = ("Segoe UI Semibold", 9)
F_TIME     = ("Consolas", 8)
F_CREDIT   = ("Segoe UI", 8)
F_CREDIT_B = ("Segoe UI Semibold", 8)
F_HERO     = ("Segoe UI Semibold", 27)     # the sign-in screen's headline
F_LEAD     = ("Segoe UI", 11)
F_PILL     = ("Segoe UI Semibold", 9)
F_CARD_H   = ("Segoe UI Semibold", 19)
F_INPUT    = ("Segoe UI", 11)
F_BTN      = ("Segoe UI Semibold", 11)
F_MINI     = ("Segoe UI Semibold", 7)      # labels on the small camera pictures
F_MINI_B   = ("Segoe UI", 6, "bold")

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
    changed = method not in ("GET", "POST")
    if changed:
        # The web host refuses PUT and DELETE before they reach the website's
        # code: send them as POST, naming the real one for backend/index.php.
        headers["X-HTTP-Method-Override"] = method
        method, body = "POST", body or b"{}"
    req = urllib.request.Request(API_BASE + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            resp = json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {"message": f"Server error ({e.code})"}
        # A backend from before that: nothing was done, so never let this 404
        # pass for "already deleted".
        if changed and e.code == 404 and "No such endpoint" in str(resp.get("message")):
            return 501, {"message": "The website's backend needs updating first."}
        return e.code, resp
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


# The website's playback is answered only while this app is open and signed in,
# so the sign-in is remembered: after a restart the app carries on by itself.
# What is kept is the session, never the password, encrypted for this Windows
# user. The website renews it at each use and ends it after 14 days unused.
SESSION_FILE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                            "NorisVue", "session.json")


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(func, data):
    """Windows' own encryption: only this Windows user can read it back."""
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    if not getattr(ctypes.windll.crypt32, func)(
            ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Windows could not protect or read the saved sign-in")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = (ctypes.c_void_p,)
        free(ctypes.cast(out.data, ctypes.c_void_p))


def load_session():
    """The refresh token kept from last time, or None."""
    try:
        with open(SESSION_FILE, encoding="utf-8") as fh:
            return _dpapi("CryptUnprotectData",
                          base64.b64decode(json.load(fh)["refresh"])).decode() or None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_session(token):
    """Keep `token` for next time; None forgets it. Never raises: without it
    the app only asks for the password again."""
    try:
        if not token:
            os.remove(SESSION_FILE)
            return
        os.makedirs(os.path.dirname(SESSION_FILE), exist_ok=True)
        with open(SESSION_FILE + ".tmp", "w", encoding="utf-8") as fh:
            json.dump({"refresh": base64.b64encode(
                _dpapi("CryptProtectData", token.encode())).decode()}, fh)
        os.replace(SESSION_FILE + ".tmp", SESSION_FILE)
    except OSError:
        pass


def find_ffmpeg():
    for c in (os.path.join(os.path.dirname(sys.executable), "ffmpeg", "bin", "ffmpeg.exe"),
              "ffmpeg", r"C:\ffmpeg\bin\ffmpeg.exe",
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


# ============================================================ automatic updates
# Only the installed app updates itself. It asks the website for update.json,
# {"build", "sha256", "signature"}, and downloads a newer build into the
# "updates" folder beside it while it runs. Nothing is closed or restarted: the
# new build takes the old one's place the next time NorisVue is opened. It
# cannot do so sooner, because a running app still reads parts of itself from
# its own .exe. The app runs as administrator, so a build is used only if its
# signature shows it came from Noris, not merely from the website.
APP_MUTEX = "Global\\NorisVueApp"      # held while the app is open; the installer looks too


def build_number():
    """This app's build, which goes up with every release though the version
    shown stays the same. 0 when unknown: then it never updates."""
    try:
        with open(os.path.join(os.path.dirname(__file__), "build_number.txt")) as fh:
            return int(fh.read().strip())
    except (OSError, ValueError):
        return 0


def install_folder():
    """Where the installer put this app; None for a loose copy or a source run."""
    folder = os.path.dirname(os.path.abspath(sys.executable))
    if getattr(sys, "frozen", False) and os.path.isfile(os.path.join(folder, "unins000.exe")):
        return folder
    return None


def signature_ok(message, signature_hex):
    """RSA PKCS#1 v1.5 with SHA-256, against UPDATE_KEY."""
    size = (UPDATE_KEY.bit_length() + 7) // 8
    try:
        sig = bytes.fromhex(signature_hex)
    except (TypeError, ValueError):
        return False
    if len(sig) != size:
        return False
    tail = (bytes.fromhex("3031300d060960864801650304020105000420")
            + hashlib.sha256(message).digest())
    want = b"\x00\x01" + b"\xff" * (size - len(tail) - 3) + b"\x00" + tail
    return pow(int.from_bytes(sig, "big"), 65537, UPDATE_KEY).to_bytes(size, "big") == want


def read_manifest(data):
    """update.json as (build, sha256) if it is genuine, else None."""
    try:
        d = json.loads(data)
        build, digest = d["build"], d["sha256"]
        if type(build) is int and re.fullmatch(r"[0-9a-f]{64}", digest) and signature_ok(
                f"NorisVue update {build} {digest}".encode(), d["signature"]):
            return build, digest
    except (ValueError, KeyError, TypeError):
        pass
    return None


def file_sha256(path):
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def waiting_update(folder):
    """The build downloaded and ready in `folder`, checked again; 0 if none."""
    try:
        with open(os.path.join(folder, "updates", "update.json"), "rb") as fh:
            m = read_manifest(fh.read(65536))
        if m and file_sha256(os.path.join(folder, "updates", "NorisVue.exe")) == m[1]:
            return m[0]
    except OSError:
        pass
    return 0


def fetch_update(folder, current):
    """Download a build newer than `current`. Returns the build now waiting,
    or 0. Raises OSError when the website or the disk fails."""
    ask = lambda name: urllib.request.Request(
        UPDATE_URL + name, headers={"Cache-Control": "no-cache", "User-Agent": "NorisVue"})
    with urllib.request.urlopen(ask("update.json"), timeout=30) as r:
        data = r.read(65536)
    m = read_manifest(data)
    waiting = waiting_update(folder)
    if not m or m[0] <= max(current, waiting):
        return waiting if waiting > current else 0
    build, digest = m
    updates = os.path.join(folder, "updates")
    os.makedirs(updates, exist_ok=True)
    part = os.path.join(updates, "download.part")
    try:
        size = 0
        with urllib.request.urlopen(ask(f"NorisVue-build-{build}.exe"), timeout=60) as r, \
                open(part, "wb") as fh:
            while chunk := r.read(1 << 18):
                size += len(chunk)
                if size > UPDATE_MAX:
                    raise OSError("the update is too large")
                fh.write(chunk)
        if file_sha256(part) != digest:
            raise OSError("the update did not arrive whole")
        os.replace(part, os.path.join(updates, "NorisVue.exe"))
        with open(os.path.join(updates, "update.json"), "wb") as fh:
            fh.write(data)
    finally:
        try:
            os.remove(part)
        except OSError:
            pass
    return build


def apply_update(folder, current):
    """Put the waiting build, if any, in this app's place. Call it before
    anything else runs, with no other copy open. True if it took over."""
    exe = os.path.abspath(sys.executable)
    old = os.path.join(folder, "NorisVue.old.exe")
    new = os.path.join(folder, "updates", "NorisVue.exe")
    if waiting_update(folder) <= current:
        return False
    try:
        os.replace(exe, old)              # Windows lets a running .exe be renamed
    except OSError:
        return False
    try:
        os.replace(new, exe)
        # Without this, a one-file app started by another shares its unpacked files.
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        subprocess.Popen([exe] + sys.argv[1:], env=env, cwd=folder)
        return True
    except OSError:                       # put things back and open as usual
        try:
            os.replace(old, exe)
        except OSError:
            pass
        return False


def hold_app_mutex():
    """Mark the app as open. (handle, was another copy already open)"""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    k.CloseHandle.argtypes = (ctypes.c_void_p,)
    ctypes.set_last_error(0)
    handle = k.CreateMutexW(None, 0, APP_MUTEX)
    # 183: it exists already; no handle: another user's copy holds it.
    return handle, not handle or ctypes.get_last_error() == 183


def self_test():
    """Open the sign-in screen briefly: 0 if it works. For build_installer.bat,
    so a build that cannot open is never sent out as an update."""
    failed = []
    try:
        app = SetupApp()
        app.report_callback_exception = lambda *e: failed.append(e)
        app.after(4000, app.destroy)
        app.mainloop()
        return 1 if failed or not build_number() else 0
    except Exception:
        return 1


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
    if brand == "cpplus_new":           # newer CP Plus firmware: realmonitor is 404
        return f"{base}/video/live?channel={channel}&subtype={sub}"
    return f"{base}/cam/realmonitor?channel={channel}&subtype={sub}"


def camera_problem(out):
    """Turn ffmpeg's complaint into (short status, plain-English message)."""
    if "401" in out:
        return "Wrong password", "Wrong username or password."
    if "404" in out:
        return "Wrong channel", ("That channel doesn't exist. Try another number.\n"
                                 "A newer CP Plus camera needs brand cpplus_new.")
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

    # Newer CP Plus cameras (/video/live) keep no footage of their own and
    # offer no replay: "" means there is no recorder to ask, only this PC.
    if path.startswith("/video/live"):
        return ""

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


# ============================================================ start at power-on
# Each camera's scripts (start_<stream>.bat, record_<stream>.bat) start at
# power-on from a Task Scheduler task, NORIS_<stream> or NORIS_REC_<stream>,
# that runs as SYSTEM, so they come back before anyone signs in. The task is
# written out in full because the short "schtasks /sc onstart" form keeps
# Windows' defaults, which suit nothing that runs day and night:
#   - it does not start while the PC is on battery (a laptop, or a desktop
#     whose UPS is plugged in by USB), and is stopped when it goes on battery;
#   - it is stopped after 3 days;
#   - it runs below normal priority, where this app's own playback starves it.
# And "at startup" never comes while Windows' Fast Startup is on: then Shut
# down hibernates the PC and switching it on resumes it, so nothing starts.
# Fast Startup is turned off, as unticking it in Power Options does.
BOOT_TASK_MARK = "NorisVue: starts at every power-on (v2)"   # in tasks made so
POWER_KEY      = r"SYSTEM\CurrentControlSet\Control\Session Manager\Power"
POWER_POLICY   = r"SOFTWARE\Policies\Microsoft\Windows\System"


def boot_task_xml(bat):
    """Task Scheduler's description of a task that runs `bat` as SYSTEM at
    every boot, for as long as it runs, on mains or battery."""
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        '  <RegistrationInfo>\n'
        '    <Author>NorisVue</Author>\n'
        f'    <Description>{xml_escape(BOOT_TASK_MARK)}</Description>\n'
        '  </RegistrationInfo>\n'
        '  <Triggers>\n'
        '    <BootTrigger>\n'
        '      <Enabled>true</Enabled>\n'
        '    </BootTrigger>\n'
        '  </Triggers>\n'
        '  <Principals>\n'
        '    <Principal id="Author">\n'
        '      <UserId>S-1-5-18</UserId>\n'
        '      <RunLevel>HighestAvailable</RunLevel>\n'
        '    </Principal>\n'
        '  </Principals>\n'
        '  <Settings>\n'
        '    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n'
        '    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n'
        '    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n'
        '    <AllowHardTerminate>true</AllowHardTerminate>\n'
        '    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>\n'
        '    <IdleSettings>\n'
        '      <StopOnIdleEnd>false</StopOnIdleEnd>\n'
        '      <RestartOnIdle>false</RestartOnIdle>\n'
        '    </IdleSettings>\n'
        '    <AllowStartOnDemand>true</AllowStartOnDemand>\n'
        '    <Enabled>true</Enabled>\n'
        '    <Hidden>false</Hidden>\n'
        '    <RunOnlyIfIdle>false</RunOnlyIfIdle>\n'
        '    <WakeToRun>false</WakeToRun>\n'
        '    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\n'
        '    <Priority>5</Priority>\n'
        '  </Settings>\n'
        '  <Actions Context="Author">\n'
        '    <Exec>\n'
        f'      <Command>"{xml_escape(bat)}"</Command>\n'
        f'      <WorkingDirectory>{xml_escape(os.path.dirname(bat))}</WorkingDirectory>\n'
        '    </Exec>\n'
        '  </Actions>\n'
        '</Task>\n')


def register_boot_task(task, bat):
    """Create or replace the task `task`, as boot_task_xml(bat). Needs
    administrator rights. A copy of the camera already running carries on.
    True if Windows took it."""
    fd, path = tempfile.mkstemp(prefix="norisvue_", suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as fh:
            fh.write(boot_task_xml(bat))
        rc, _ = run(["schtasks", "/create", "/tn", task, "/xml", path, "/f"], timeout=60)
        return rc == 0
    except OSError:
        return False
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def boot_task_bat(task_xml):
    """The script a task runs, read from its XML; "" if it runs no .bat."""
    m = re.search(r'<Command>\s*"?([^"<]+?\.bat)"?\s*</Command>', task_xml, re.I)
    return xml_unescape(m.group(1)) if m else ""


def startup_folder():
    """The signed-in user's Startup folder: what is in it runs at sign-in."""
    return os.path.join(os.environ.get("APPDATA", ""),
                        r"Microsoft\Windows\Start Menu\Programs\Startup")


def hidden_launcher(bat):
    """A .vbs that runs `bat` with no window at all. A .bat started at
    sign-in shows a console window, however briefly; this shows nothing."""
    return ("' NorisVue - runs the camera quietly\r\n"
            f'CreateObject("WScript.Shell").Run """{bat}""", 0, False\r\n')


def login_stubs():
    """Cameras that start only when someone signs in, because NorisVue ran
    without administrator rights when they were set up: (name, stub, script)
    for each launcher it left in the Startup folder. Only a stub that runs
    this app's own script for the camera it is named after is returned."""
    folder = startup_folder()
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    found = []
    for fn in names:
        name, ext = os.path.splitext(fn)
        if ext.lower() not in (".bat", ".vbs"):
            continue
        stub = os.path.join(folder, fn)
        try:
            with open(stub, errors="replace") as fh:
                m = re.search(r'"+([^"\r\n]+?\.(?:bat|vbs))"+', fh.read(4096), re.I)
        except OSError:
            continue
        if not m:
            continue
        bat = os.path.splitext(m.group(1))[0] + ".bat"
        want = f"record_{name[4:]}.bat" if name.startswith("REC_") else f"start_{name}.bat"
        if os.path.basename(bat).lower() == want.lower() and os.path.isfile(bat):
            found.append((name, stub, bat))
    return found


def fast_startup_on():
    """Is Windows' Fast Startup on? A group policy that requires it wins."""
    import winreg

    def value(sub):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub) as k:
                return winreg.QueryValueEx(k, "HiberbootEnabled")[0]
        except OSError:
            return None
    return value(POWER_POLICY) == 1 or value(POWER_KEY) == 1


def turn_off_fast_startup():
    """Turn Fast Startup off. Needs administrator rights. True if it is off."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POWER_KEY, 0,
                            winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "HiberbootEnabled", 0, winreg.REG_DWORD, 0)
    except OSError:
        pass
    return not fast_startup_on()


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
    (restarted if it stops), and a clean-up every minute that deletes each of
    this camera's recordings once all of it is older than `days` (its last
    write, where it ends, is), then, while the disk is low, the oldest
    recordings of every camera on this PC, oldest first, as a DVR overwrites,
    and last writes index.csv. Each camera's newest file is never deleted for
    space: it may be the one being written. The clean-up reads KEEP_DAYS and
    REC from the environment, so neither needs quoting for PowerShell. It
    goes inside "…" on a .bat line, so it holds no double quote and no "%".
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
    # $f: every camera's recordings but its newest, oldest first. Files are
    # named by when they start, so sorting by name sorts by time.
    clean =("$d = $env:REC; $top = [IO.Path]::GetDirectoryName($d); "
             "$cut = (Get-Date).AddDays(0 - [int]$env:KEEP_DAYS); "
             "Get-ChildItem -LiteralPath $d -Filter *.mkv | "
             "Where-Object { $_.LastWriteTime -lt $cut } | "
             "Remove-Item -Force -ErrorAction SilentlyContinue; "
             "$f = @(Get-ChildItem -LiteralPath $top -Directory | ForEach-Object { "
             "$g = @(Get-ChildItem -LiteralPath $_.FullName -Filter *.mkv | Sort-Object Name); "
             "if ($g.Count -gt 1) { $g[0..($g.Count - 2)] } } | Sort-Object Name); "
             "$i = 0; "
             "while ($i -lt $f.Count -and "
             f"(New-Object IO.DriveInfo $d).AvailableFreeSpace -lt {REC_MIN_FREE_GB}GB) "
             "{ Remove-Item -LiteralPath $f[$i].FullName -Force "
             "-ErrorAction SilentlyContinue; $i++ }; ")
    # index.csv: a line per file kept, oldest first - when it starts (from its
    # name) and ends (its last write), this PC's time, its length in seconds,
    # its size and its name. Written beside it and then moved over it, so a
    # reader never finds half a list.
    clean += ("$rows = @(foreach ($x in @(Get-ChildItem -LiteralPath $d -Filter *.mkv "
              "| Sort-Object Name)) { "
              "try { $s = [datetime]::ParseExact($x.BaseName, 'yyyy-MM-dd_HH-mm-ss', $null) } "
              "catch { continue }; "
              "$e = $x.LastWriteTime; if ($e -lt $s) { $e = $s }; "
              "'{0:yyyy-MM-dd HH:mm:ss},{1:yyyy-MM-dd HH:mm:ss},{2},{3},{4}' -f "
              "$s, $e, [math]::Round(($e - $s).TotalSeconds), $x.Length, $x.Name }); "
              f"$t = Join-Path $d '{REC_INDEX}.tmp'; "
              "@('start,end,seconds,bytes,file') + $rows | "
              "Set-Content -LiteralPath $t -Encoding ASCII; "
              f"Move-Item -LiteralPath $t -Destination (Join-Path $d '{REC_INDEX}') -Force")
    lines = [
        "@echo off",
        f"rem NorisVue - records {name} on this PC, for playback.",
        "rem It runs apart from the live stream and never touches it.",
        "rem Keeps exactly KEEP_DAYS days: each 10-minute file is deleted as",
        "rem soon as all of it is older than that, checked every minute.",
        f"rem {REC_INDEX}, beside the recordings, lists every file kept, with",
        "rem when it starts and ends. Change KEEP_DAYS in NorisVue (Playback tab),",
        "rem or here and restart this script.",
        "rem When the disk runs low, the oldest recordings of any camera on",
        "rem this PC are deleted first, so recording never stops.",
        REC_SCRIPT_MARK,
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


def stop_streamer(stream):
    """End a camera's live stream on this PC (its start_<stream>.bat and the
    ffmpeg sending it), however it was started. Its recorder, and a website
    playback (sent as <stream>_pb), are other processes and are left alone.
    One started at boot needs administrator rights to stop. `stream` holds
    only letters, digits, _ and -, as the website names streams."""
    bat = r"[/\\]start_" + stream + r"\.bat"
    out = r"[/\\]" + stream + r"(\\index\.m3u8)?\x22?\s*$"   # rtmp://…/<stream> or …\<stream>\index.m3u8
    ps = (f"$bat = '{bat}'; $out = '{out}'; "
          "Get-CimInstance Win32_Process | Where-Object { "
          "($_.Name -eq 'cmd.exe' -and $_.CommandLine -match $bat) -or "
          "($_.Name -eq 'ffmpeg.exe' -and $_.CommandLine -match $out) } | "
          "ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }")
    run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=60)
    time.sleep(1)                             # let go of the files being written


# ==================================================== a camera's IP address
# The address is written in the camera's scripts on this PC, start_<stream>.bat
# and record_<stream>.bat. When it is changed on the website (Cameras > Edit),
# the scripts follow within a minute, while NorisVue is open and signed in.
ADDR_EVERY_S = 60
ADDR_RETRY_S = 300    # an address that did not answer is tried again this often
ADDR_FILE    = os.path.join(os.path.dirname(SESSION_FILE), "addresses.json")
ADDR_IN_BAT  = re.compile(rb'(-i\s+"rtsp://(?:[^"/@]*@)?)([^":/@]+)')


def clean_address(text):
    """An IP address or host name, or None. It goes into scripts that run with
    full rights, so nothing else may get through."""
    text = (text or "").strip()
    if re.fullmatch(r"[\d.]+", text):
        try:
            return str(ipaddress.IPv4Address(text))
        except ValueError:
            return None
    ok = re.fullmatch(r"(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?"
                      r"(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)*", text)
    return text if ok else None


def is_private_ip(text):
    try:
        return ipaddress.IPv4Address(text).is_private
    except ValueError:
        return False


def url_address(url):
    return urlsplit(url).hostname or ""


def with_address(url, address):
    """The camera's rtsp:// address with another IP in it."""
    return re.sub(r"^(rtsp://(?:[^/@]*@)?)[^:/]+", lambda m: m[1] + address, url)


def camera_answers(ffmpeg, url):
    """None if video arrives from `url`, else what is wrong, in a few words."""
    _rc, out = run([ffmpeg, "-hide_banner", "-rtsp_transport", "tcp", "-i", url,
                    "-t", "1", "-f", "null", "-"], timeout=25)
    if re.search(r"Video:\s*\w+", out):
        return None
    if re.search(r"\b401 Unauthorized", out):
        return "the username or password is wrong there"
    if re.search(r"\b404 Not Found", out):
        return "that device has no such channel"
    return "no camera answered"


def change_address(root, stream, address):
    """Point a camera's live stream and recorder on this PC at `address`, and
    restart them. Its login, channel and recordings stay. Raises OSError, with
    the old scripts running again, if they can't be changed."""
    new = {}
    for bat in (os.path.join(root, f"start_{stream}.bat"), rec_script(root, stream)):
        if os.path.isfile(bat):
            with open(bat, "rb") as fh:
                old = fh.read()
            text, n = ADDR_IN_BAT.subn(lambda m: m[1] + address.encode(), old)
            if not n:
                raise OSError(f"no camera address found in {bat}")
            new[bat] = (old, text)
    # Stopped first: cmd reads a running script from the disk as it goes.
    stop_streamer(stream)
    if rec_script(root, stream) in new:
        stop_recorder(stream)
    done = []
    try:
        for bat, (_old, text) in new.items():
            done.append(bat)
            with open(bat, "wb") as fh:
                fh.write(text)
    except OSError:
        for bat in done:
            try:
                with open(bat, "wb") as fh:
                    fh.write(new[bat][0])
            except OSError:
                pass
        raise
    finally:
        for bat in new:
            vbs = os.path.splitext(bat)[0] + ".vbs"
            subprocess.Popen(["wscript.exe", vbs] if os.path.isfile(vbs)
                             else ["cmd", "/c", bat], creationflags=NO_WINDOW)


# ======================================================= website playback
# The website's Playback page cannot reach this PC, so it leaves a request:
# POST /playback/start queues a job naming the camera's stream with "_pb"
# added, the moment wanted and for how long, and the player starts waiting on
# that "_pb" address. While NorisVue is open and signed in, PlaybackRelay
# asks GET /playback/jobs for new requests every few seconds and, for each,
# starts an ffmpeg that plays that moment in real time and sends it where the
# camera's live stream goes, under the "_pb" name.
#
# The footage comes from this PC's recordings when they cover the moment,
# else from the recorder's own disk, as the Playback tab does. Recordings in
# H.264, which every browser plays, are sent as the camera made them: that
# takes almost no CPU, so a busy PC still sends them in real time. Anything
# else (H.265, or more than RELAY_COPY_KBPS) is encoded to 720p H.264 on at
# most PB_THREADS threads, so live never starves. Each
# request plays for as long as it asks (5 minutes from the website); asking
# again for the same camera, at another moment, replaces it.
RELAY_POLL_S = 2      # how often to ask the website for new requests
RESUME_RETRY_S = 10   # how often to retry signing in by itself when offline
RELAY_MAX    = 4      # most website playbacks at once; the oldest ends first
# And so the website's Playback page can show what can be played, the relay
# tells it every RELAY_REPORT_S which times this PC holds for each camera:
# POST /playback/recordings, as spans of unbroken recording on this PC's clock.
RELAY_REPORT_S = 60
REC_SPAN_GAP_S = 15   # files closer than this make one unbroken span
# The first seconds are sent at once, so the picture starts sooner and has some
# in hand against stutter. The streaming server keeps only its last 7 pieces of
# video, often 2 s each: much more than this and the start would be lost.
RELAY_BURST_S = 12
RELAY_COPY_KBPS = 3000   # recordings above this are too heavy to send as they are
# Constant quality, so a still scene takes far less than the cap, and a key
# frame every 4 s: fewer, longer pieces for a viewer on a slow network.
RELAY_VIDEO  = ["-vf", "scale=-2:720",
                "-c:v", "libx264", "-preset", "veryfast",
                "-bf", "0", "-crf", "25", "-maxrate", "1500k", "-bufsize", "3000k",
                "-g", "250", "-sc_threshold", "0",
                "-force_key_frames", "expr:gte(t,n_forced*4)"]


def can_copy(ffmpeg, recording):
    """Can this recording, from list_recordings, go to a browser as it is?"""
    start, end, path, size = recording
    secs = (end - start).total_seconds()
    if secs <= 0 or size * 8 / secs > RELAY_COPY_KBPS * 1000:
        return False
    _rc, out = run([ffmpeg, "-hide_banner", "-i", path], timeout=15)
    return re.search(r"Video: h264\b", out) is not None


def recording_spans(files):
    """files, from list_recordings, as spans of unbroken recording,
    [[start, end], ...], oldest first: a file that starts where the last
    ended, give or take REC_SPAN_GAP_S, carries its span on."""
    spans = []
    for start, end, _path, _size in files:
        if spans and (start - spans[-1][1]).total_seconds() <= REC_SPAN_GAP_S:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    return spans


class PlaybackRelay:
    """Plays the website's playback requests from this PC, and tells the
    website what this PC has recorded. The window calls start() once signed
    in and stop() when signing out or closing; the work runs on threads of
    its own."""

    def __init__(self, app):
        self.app = app
        self.burst = False            # can this ffmpeg send the start at once?
        self.procs = {}               # "_pb" stream name -> (Popen, log file)
        self.lock = threading.Lock()
        self.ev = threading.Event()   # set: the current thread should end
        self.thread = None

    def start(self):
        if self.thread and self.thread.is_alive() and not self.ev.is_set():
            return
        self.ev = threading.Event()   # its own, so an ending thread stays ended
        self.thread = threading.Thread(target=self._loop, args=(self.ev,), daemon=True)
        self.thread.start()
        threading.Thread(target=self._report_loop, args=(self.ev,), daemon=True).start()
        threading.Thread(target=self._address_loop, args=(self.ev,), daemon=True).start()

    def stop(self):
        """Stop taking requests and end every playback this PC is sending."""
        self.ev.set()
        with self.lock:
            for name in list(self.procs):
                self._end(name)

    # ---------- the thread
    def _loop(self, ev):
        ff, old_ff, said = None, False, set()
        while not ev.wait(RELAY_POLL_S):
            self._reap()
            if not self.app.token:
                continue
            if ff is None:
                ff = self.app.ffmpeg or find_ffmpeg()
                if ff is None:
                    if "ffmpeg" not in said:
                        said.add("ffmpeg")
                        self.app.log("… Website playback needs ffmpeg: install it on "
                                     "the “Add camera” tab", "warn")
                    continue
                major = ffmpeg_major(ff) or 99
                old_ff, self.burst = major < 5, major >= 7
            st, resp = self.app._api("GET", "/playback/jobs", timeout=15)
            if st != 200:
                if st not in said:            # say each kind of failure once
                    said.add(st)
                    why = resp.get("message") or f"error {st}"
                    self.app.log(f"… Website playback requests could not be read: {why}",
                                 "warn")
                ev.wait(30 if st else 10)
                continue
            for job in resp.get("data") or []:
                if ev.is_set():
                    break
                try:
                    self._serve(job, ff, old_ff)
                except Exception as e:        # one bad request must not end the relay
                    self.app.log(f"… Website playback failed: {e}", "warn")

    def _report_loop(self, ev):
        """Every RELAY_REPORT_S, tell the website which times this PC holds
        for each of its cameras, for the Playback page's timeline."""
        said, wait = set(), 5                 # the first report soon after signing in
        while not ev.wait(wait):
            wait = RELAY_REPORT_S
            if not self.app.token:
                continue
            try:
                cams = self._recorded()
            except Exception as e:            # a folder being changed meanwhile
                cams = []
                if "read" not in said:
                    said.add("read")
                    self.app.log(f"… Could not read this PC's recordings: {e}", "warn")
            if not cams:
                continue
            st, resp = self.app._api("POST", "/playback/recordings",
                                     {"cameras": cams}, timeout=20)
            if st == 200:
                gone = set((resp.get("data") or {}).get("unknown") or []) - said
                if gone:                      # named once: they are not on the website
                    said |= gone
                    self.app.log("… Recorded here but not a camera on the website: "
                                 + ", ".join(sorted(gone)), "warn")
            elif st not in said:              # say each kind of failure once
                said.add(st)
                why = resp.get("message") or f"error {st}"
                self.app.log(f"… The website could not be told what is recorded: {why}",
                             "warn")

    def _address_loop(self, ev):
        """Follow camera addresses changed on the website."""
        tried = {}                            # (stream, address) -> when it last failed
        wait = 3
        while not ev.wait(wait):
            wait = ADDR_EVERY_S
            if not self.app.token or self.app.busy or not is_admin():
                continue
            try:
                self._follow_addresses(tried)
            except Exception as e:            # never let it end the thread
                self.app.log(f"… Could not check camera addresses: {e}", "warn")

    def _follow_addresses(self, tried):
        root = self._root()
        local = find_local_cameras(root)
        st, resp = self.app._api("GET", "/cameras") if local else (0, {})
        if st != 200:
            return
        rows = {c.get("stream_name"): c for c in resp.get("data") or []}
        try:
            with open(ADDR_FILE, encoding="utf-8") as fh:
                seen = dict(json.load(fh))
        except (OSError, ValueError, TypeError):
            seen = {}
        before = dict(seen)
        for cam in local:
            stream, now = cam["stream"], url_address(cam["url"])
            want = clean_address((rows.get(stream) or {}).get("camera_ip"))
            # Only an address on a private network: the camera's password is
            # sent to it, and the website should not be able to send that out.
            if not want or not is_private_ip(want):
                continue
            if want == now:
                seen[stream] = want
                continue
            if time.monotonic() - tried.get((stream, want), -ADDR_RETRY_S) < ADDR_RETRY_S:
                continue
            ff = self.app.ffmpeg or find_ffmpeg()
            if ff is None:
                return
            # Not changed on the website since last time: then this PC may be
            # the one that is right, unless its own address is dead.
            if seen.get(stream) in (None, want) and camera_answers(ff, cam["url"]) is None:
                tried[(stream, want)] = time.monotonic()
                continue
            first = (stream, want) not in tried
            why = camera_answers(ff, with_address(cam["url"], want))
            if why:
                tried[(stream, want)] = time.monotonic()
                if first:
                    self.app.log(f"… {cam['name']}: the website says {want}, but {why}. "
                                 f"Staying on {now}; trying again every few minutes.", "warn")
                continue
            if self.app.busy:
                break
            with self.app.addr_lock:
                change_address(root, stream, want)
            seen[stream] = want
            self.app.log(f"✔ {cam['name']} moved from {now} to {want}, as set on the "
                         "website", "ok")
            self.app.address_changed()
        if seen != before:
            os.makedirs(os.path.dirname(ADDR_FILE), exist_ok=True)
            with open(ADDR_FILE, "w", encoding="utf-8") as fh:
                json.dump(seen, fh)

    def _recorded(self):
        """This PC's cameras, as POST /playback/recordings takes them."""
        root, f, now = self._root(), "%Y-%m-%d %H:%M:%S", datetime.now()
        out = []
        for cam in find_local_cameras(root):
            files = list_recordings(rec_folder(root, cam["stream"]))
            newest = files[-1][1] if files else None
            out.append({
                "stream": cam["stream"],
                "keep_days": read_keep_days(root, cam["stream"]),
                "spans": [[s.strftime(f), e.strftime(f)] for s, e in recording_spans(files)],
                "files": len(files),
                "bytes": sum(n for *_x, n in files),
                "recording": newest is not None
                             and (now - newest).total_seconds() < REC_ACTIVE_S,
            })
        return out

    def _root(self):
        try:
            return self.app._save_root()
        except Exception:                     # the window is between screens
            return DEFAULT_ROOT

    def _serve(self, job, ff, old_ff):
        """Start playing one request from GET /playback/jobs."""
        name = re.sub(r"[^A-Za-z0-9_\-]", "", str(job.get("stream_name") or ""))
        if not name.endswith("_pb"):
            return
        root = self._root()
        cam = next((c for c in find_local_cameras(root)
                    if c["stream"].lower() == name[:-3].lower()), None)
        if cam is None:
            self.app.log(f"… Website playback asked for {name[:-3]}, "
                         "which is not a camera on this PC", "warn")
            return
        try:
            when = datetime.strptime(str(job.get("start_at"))[:19], "%Y-%m-%d %H:%M:%S")
            dur = max(30, min(3600, int(job.get("duration") or 300)))
        except (TypeError, ValueError):
            return
        src, frm, video = self._source(root, cam, when, dur, job.get("rtsp_url"),
                                       ff, old_ff)
        if src is None:
            self.app.log(f"… Website playback: nothing recorded for {cam['name']} "
                         f"at {when:%d %b %Y, %H:%M:%S}", "warn")
            return
        out = self._output(root, cam["stream"], name)
        cmd = [ff, "-hide_banner", "-nostats", "-loglevel", "warning", *src,
               "-t", str(dur), "-map", "0:v:0", *video, "-an", *out]
        logs = os.path.join(root, "logs")
        os.makedirs(logs, exist_ok=True)
        with self.lock:
            self._end(name)                   # the same camera, another moment
            while len(self.procs) >= RELAY_MAX:
                self._end(next(iter(self.procs)))
            fh = open(os.path.join(logs, f"{name}.log"), "w", errors="replace")
            try:
                p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=fh,
                                     creationflags=NO_WINDOW)
            except OSError:
                fh.close()
                raise
            self.procs[name] = (p, fh)
        self.app.log(f"▶ Website playback: {cam['name']} from "
                     f"{when:%d %b %Y, %H:%M:%S}, from {frm}", "ok")

    def _source(self, root, cam, when, dur, job_url, ff, old_ff):
        """ffmpeg's input arguments for `dur` seconds from `when`, where the
        footage comes from, and its arguments for the video; (None, "", [])
        if there is none."""
        encode = [*RELAY_VIDEO, "-threads", str(PB_THREADS)]
        files = list_recordings(rec_folder(root, cam["stream"]))
        at = min(when, datetime.now() - timedelta(seconds=REC_LAG_S))   # not on disk yet
        pick = pick_recording(files, at)
        if pick is None or files[pick[0]][0] > at:
            # This PC did not record that moment: ask the recorder.
            url = playback_url(cam["url"], when, when + timedelta(seconds=dur))
            if url is None:                   # "" = this camera has no recorder
                url = job_url
            if url:
                return (["-re", "-rtsp_transport", "tcp",
                         "-stimeout" if old_ff else "-timeout", "15000000",
                         "-fflags", "+genpts", "-i", url], "the recorder", encode)
            if pick is None:
                return None, "", []
            # No recorder to ask: the next thing this PC recorded.
        i, offset = pick
        # The recordings from that moment on, played one after another.
        lines = ["ffconcat version 1.0"]
        for n, (start, _end, path, _size) in enumerate(files[i:]):
            if n and start > at + timedelta(seconds=dur):
                break
            lines.append("file '" + path.replace("\\", "/").replace("'", "'\\''") + "'")
            if n == 0 and offset > 0:
                lines.append(f"inpoint {offset:.3f}")
        lst = os.path.join(tempfile.gettempdir(), f"norisvue_{cam['stream']}_pb.ffconcat")
        with open(lst, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        # Sent as it is, playback starts at the key frame before the moment
        # asked for: a few seconds early at most.
        video = ["-c:v", "copy"] if can_copy(ff, files[i]) else encode
        pace = (["-readrate", "1", "-readrate_initial_burst", str(RELAY_BURST_S)]
                if self.burst else ["-re"])
        return ([*pace, "-f", "concat", "-safe", "0", "-i", lst],
                "this PC's recordings", video)

    def _output(self, root, stream, name):
        """Where the playback goes: the server the camera's live stream is
        pushed to or, for a camera this PC serves itself, a folder beside
        its live one."""
        try:
            with open(os.path.join(root, f"start_{stream}.bat"), errors="replace") as fh:
                m = re.search(r"rtmp://([^/\s\"]+)/", fh.read())
        except OSError:
            m = None
        if m:
            return ["-f", "flv", f"rtmp://{m.group(1)}/{name}"]
        folder = os.path.join(root, name)
        os.makedirs(folder, exist_ok=True)
        for fn in os.listdir(folder):         # never show the last playback's end
            if fn.lower().endswith((".ts", ".m3u8")):
                try:
                    os.remove(os.path.join(folder, fn))
                except OSError:
                    pass
        return ["-f", "hls", "-hls_time", "2", "-hls_list_size", "10",
                "-hls_delete_threshold", "6",
                "-hls_flags", "delete_segments+omit_endlist+independent_segments",
                os.path.join(folder, "index.m3u8")]

    # ---------- the ffmpegs (call with self.lock held)
    def _end(self, name):
        p, fh = self.procs.pop(name, (None, None))
        if p is None:
            return
        try:
            p.kill()
            p.wait(timeout=5)
        except Exception:
            pass
        fh.close()

    def _reap(self):
        """Forget playbacks that have finished."""
        with self.lock:
            for name, (p, fh) in list(self.procs.items()):
                if p.poll() is not None:
                    del self.procs[name]
                    fh.close()


# ================================================================ motion
_TWEENS = {}                       # key -> the running tween's number
_TWEEN_NO = itertools.count(1)


def ease(t):
    """Soft: quick to start, settling gently (a cubic ease-out)."""
    return 1 - (1 - t) ** 3


def tween(widget, key, dur, step, done=None, eased=True):
    """Call step(e) as e goes from 0 to 1 over dur seconds, every
    ANIM_STEP_MS, eased unless eased=False; then done(). A tween with the
    same key replaces one still running. Stops quietly if what it changes is
    closed meanwhile. With Windows' animations off, it jumps to the end."""
    no = _TWEENS[key] = next(_TWEEN_NO)
    t0 = time.monotonic()

    def tick():
        if _TWEENS.get(key) != no:
            return
        t = min(1.0, (time.monotonic() - t0) / dur) if ANIMATE and dur > 0 else 1.0
        try:
            step(ease(t) if eased else t)
            if t < 1:
                widget.after(ANIM_STEP_MS, tick)
                return
        except tk.TclError:
            _TWEENS.pop(key, None)
            return
        _TWEENS.pop(key, None)
        if done:
            done()

    tick()


def stop_tween(key):
    _TWEENS.pop(key, None)


# ================================================================ widgets
_FONTS = {}


def text_width(text, font):
    """How many pixels `text` takes in `font`."""
    f = _FONTS.get(font)
    if f is None:
        f = _FONTS[font] = tkfont.Font(font=font)
    return f.measure(text)


def line_height(font):
    """The height of one line of `font`, in pixels."""
    f = _FONTS.get(font)
    if f is None:
        f = _FONTS[font] = tkfont.Font(font=font)
    return f.metrics("linespace")


def elide(text, font, room):
    """`text`, cut short with an ellipsis if it is wider than `room` pixels."""
    if text_width(text, font) <= room:
        return text
    while text and text_width(text + "…", font) > room:
        text = text[:-1]
    return text.rstrip() + "…"


def round_rect(cv, x1, y1, x2, y2, r, **kw):
    """A rounded rectangle on a canvas (a smoothed polygon: tkinter has none)."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = (x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
           x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2,
           x1 + r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r,
           x1, y1 + r, x1, y1)
    return cv.create_polygon(pts, smooth=True, **kw)


def logo(parent, size=40):
    """The brand mark: the website's video-camera icon on a blue gradient
    square, with smoothed edges (see "glass" below)."""
    bg = parent.cget("bg")
    cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
    scene = Scene(size, size, bg)
    scene.add(brand_mark((0, 0, size, size), glow=False))
    cv.picture = scene.picture((0, 0, size, size))      # kept: tkinter drops unreferenced images
    cv.create_image(0, 0, image=cv.picture, anchor="nw")
    return cv


def avatar(parent, name, size=34):
    """The user's initials in a round badge."""
    cv = tk.Canvas(parent, width=size, height=size, bg=parent.cget("bg"),
                   highlightthickness=0, bd=0)
    cv.create_oval(1, 1, size - 1, size - 1, fill=ACTIVE, outline=ACTIVE_L)
    initials = "".join(w[0] for w in (name or "").split()[:2]).upper() or "?"
    cv.create_text(size / 2, size / 2, text=initials, fill="#ffffff",
                   font=("Segoe UI Semibold", 9))
    return cv


class Btn(tk.Frame):
    """Flat button with a hover state — tkinter's own looks dated."""

    # background, text, hover background, border. None: the colour it sits on.
    KINDS = {
        "primary": (PRIMARY, "#ffffff", PRIMARY_H, PRIMARY),
        "ghost":   ("#101a36", TEXT, "#18264d", LINE),
        "quiet":   (None, MUTED, "#16213f", None),
        "on":      (ACTIVE, "#ffffff", ACTIVE_H, ACTIVE_L),   # the chosen one of a row
        "danger":  ("#101a36", BAD, "#2a1628", LINE),         # removes something
    }

    def __init__(self, parent, text, command, kind="ghost", width=None, small=False, **kw):
        try:
            self.base = parent.cget("bg")
        except tk.TclError:
            self.base = BG
        super().__init__(parent, highlightthickness=1, **kw)
        self.command = command
        self.enabled = True
        self.lbl = tk.Label(self, text=text, font=("Segoe UI Semibold", 9 if small else 10),
                            cursor="hand2", padx=11 if small else 18, pady=4 if small else 8)
        if width:
            self.lbl.configure(width=width)
        self.lbl.pack(fill="both", expand=True)
        self.set_kind(kind)
        for w in (self, self.lbl):
            w.bind("<Enter>", self._on)
            w.bind("<Leave>", self._off)
            w.bind("<Button-1>", self._click)

    def _paint(self, bg, line):
        self.configure(bg=bg, highlightbackground=line, highlightcolor=line)
        self.lbl.configure(bg=bg, fg=self.fg if self.enabled else MUTED)

    def _on(self, _e=None):
        if self.enabled:
            self._paint(self.hover, self.hover_line)

    def _off(self, _e=None):
        self._paint(self.bg, self.line)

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
        bg, self.fg, self.hover, line = self.KINDS[kind]
        self.bg = bg or self.base
        self.line = line or self.bg
        self.hover_line = (LINE_2 if kind == "ghost" else BAD if kind == "danger"
                           else (line or self.hover))
        self._paint(self.bg, self.line)


def card(parent, **kw):
    return tk.Frame(parent, bg=PANEL, highlightthickness=1,
                    highlightbackground=LINE, **kw)


def entry(parent, value="", show=None, width=26):
    e = tk.Entry(parent, width=width, show=show, bg=PANEL_2, fg=TEXT,
                 insertbackground=ACCENT, relief="flat", font=F_BODY,
                 highlightthickness=1, highlightbackground=LINE,
                 highlightcolor=ACCENT, disabledbackground=SIDEBAR,
                 disabledforeground=FAINT, selectbackground=PRIMARY,
                 selectforeground="#ffffff")
    if value:
        e.insert(0, value)
    return e


# ================================================================ glass
# The sign-in screen is the website's: panes of frosted glass over a navy
# background lit blue from the top left and teal from the bottom right.
# tkinter has no see-through widgets, so the glass is painted the way a
# browser composes it: each pixel is worked out from what lies beneath, and
# every rounded edge is smoothed. Broad areas change slowly, so they are
# worked out every few pixels and enlarged; edges, corners and small parts
# are worked out pixel by pixel.

GLASS_STEP   = 4                               # px between worked-out points
GLASS        = ((23, 34, 64), .50)             # the website's --glass
GLASS_TOP    = ((22, 33, 64), .72)             # its taller panes: --panel-bg
GLASS_BOTTOM = ((13, 21, 44), .62)
GLASS_LINE   = ((148, 170, 220), .14)          # 1 px border
GLASS_HI     = ((255, 255, 255), .05)          # light along the top edge
GLASS_SHADOW = (18, 50, -26, (0, 0, 0), .85)   # as CSS box-shadow: dy, blur, spread
FIELD        = ((8, 14, 32), .45)              # text boxes
FIELD_ON     = ((36, 51, 90), .55)             # ... while typing
FIELD_LINE   = ((148, 170, 220), .16)
FIELD_LINE_H = ((148, 170, 220), .24)          # ... under the mouse
FIELD_RING   = (3, (56, 189, 248), .30)        # ... while typing: width, colour, alpha
SKY          = (56, 189, 248)
INK          = "#7dd3fc"                       # the website's --primary-ink
TEXT_2       = "#b6c2d9"
BTN_STOPS    = ((0, (14, 165, 233)), (1, (37, 99, 235)))
BRAND_STOPS  = ((0, (56, 189, 248)), (.6, (37, 99, 235)), (1, (79, 70, 229)))
TILE_STOPS   = ((0, (21, 34, 74)), (.55, (13, 23, 53)), (1, (10, 18, 41)))


def _rgb(c):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _hex(c):
    return "#%02x%02x%02x" % tuple(min(255, max(0, int(v + .5))) for v in c)


def _mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _sat_matrix(s):
    return ((.213 + .787 * s, .715 - .715 * s, .072 - .072 * s),
            (.213 - .213 * s, .715 + .285 * s, .072 - .072 * s),
            (.213 - .213 * s, .715 - .715 * s, .072 + .928 * s))


SAT = _sat_matrix(1.5)      # the website's glass: saturate(150%) on what is behind


def _clamp(v):
    return 0.0 if v < 0 else 255.0 if v > 255 else v


def _saturate(c):
    """The CSS saturate() filter, as the website's glass applies it to what is behind."""
    r, g, b = c
    (a0, a1, a2), (b0, b1, b2), (c0, c1, c2) = SAT
    return (_clamp(a0 * r + a1 * g + a2 * b), _clamp(b0 * r + b1 * g + b2 * b),
            _clamp(c0 * r + c1 * g + c2 * b))


def _cov(d):
    """How much of a pixel a shape covers, from the pixel centre's distance
    to the shape's edge (negative inside): what makes edges smooth."""
    return 0.0 if d >= .5 else 1.0 if d <= -.5 else .5 - d


def _rr_sdf(x, y, x1, y1, x2, y2, r):
    """Distance from (x, y) to the edge of a rounded rectangle, negative inside."""
    qx = abs(x - (x1 + x2) / 2) - ((x2 - x1) / 2 - r)
    qy = abs(y - (y1 + y2) / 2) - ((y2 - y1) / 2 - r)
    if qx > 0 and qy > 0:
        return math.sqrt(qx * qx + qy * qy) - r
    return (qx if qx > qy else qy) - r


def _seg_dist(px, py, ax, ay, bx, by):
    """Distance from (px, py) to the line segment a-b."""
    dx, dy = bx - ax, by - ay
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _stops(stops, t):
    """The colour at t (0 to 1) along gradient stops ((t, rgb), ...)."""
    if t <= stops[0][0]:
        return stops[0][1]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            return _mix(c0, c1, (t - t0) / (t1 - t0))
    return stops[-1][1]


def linear(box, deg, stops):
    """A CSS linear-gradient(deg, stops) over box: a function (x, y) -> rgb."""
    x1, y1, x2, y2 = box
    ux, uy = math.sin(math.radians(deg)), -math.cos(math.radians(deg))
    span = abs((x2 - x1) * ux) + abs((y2 - y1) * uy)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    lut = [_stops(stops, i / 1023) for i in range(1024)]     # looked up: it's per pixel

    def at(x, y):
        i = int((((x - cx) * ux + (y - cy) * uy) / span + .5) * 1023 + .5)
        return lut[0 if i < 0 else 1023 if i > 1023 else i]
    return at


def opaque(colours):
    """A fill that hides what is beneath: colours(x, y) at full strength."""
    return lambda x, y: (colours(x, y), 1.0)


def vglass(box, top, bottom):
    """A glass tint that changes from top to bottom of box."""
    y1, y2 = box[1], box[3]
    (c1, a1), (c2, a2) = top, bottom

    def at(_x, y):
        t = min(1.0, max(0.0, (y - y1) / (y2 - y1)))
        return _mix(c1, c2, t), a1 + (a2 - a1) * t
    at.rows = True              # the same all along a row
    return at


def tile_fill(box):
    """The website's empty camera tile: a navy gradient, lighter in the middle."""
    x1, y1, x2, y2 = box
    grad = linear(box, 165, TILE_STOPS)
    cx, cy = (x1 + x2) / 2, y1 + .42 * (y2 - y1)
    rx, ry = .853 * (x2 - x1), .716 * (y2 - y1)      # CSS "ellipse at 50% 42%"

    def at(x, y):
        c = grad(x, y)
        dx, dy = (x - cx) / rx, (y - cy) / ry
        t = math.sqrt(dx * dx + dy * dy) / .70
        return (_mix(c, (59, 89, 160), .28 * (1 - t)) if t < 1 else c), 1.0
    return at


def _clip_out(seg, boxes):
    """The parts of line segment (x1, y1, x2, y2) outside every box."""
    parts = [seg]
    for bx1, by1, bx2, by2 in boxes:
        kept = []
        for ax, ay, bx, by in parts:
            dx, dy = bx - ax, by - ay
            t0, t1 = 0.0, 1.0           # Liang-Barsky: where the segment is inside the box
            for p, q in ((-dx, ax - bx1), (dx, bx2 - ax), (-dy, ay - by1), (dy, by2 - ay)):
                if p == 0:
                    if q < 0:
                        t0, t1 = 1.0, 0.0
                elif p < 0:
                    t0 = max(t0, q / p)
                else:
                    t1 = min(t1, q / p)
            if t0 >= t1:
                kept.append((ax, ay, bx, by))
                continue
            if t0 > 0:
                kept.append((ax, ay, ax + dx * t0, ay + dy * t0))
            if t1 < 1:
                kept.append((ax + dx * t1, ay + dy * t1, bx, by))
        parts = kept
    return parts


def _stroke(half, d, k):
    return max(0.0, min(1.0, half + .5 - d * k))


def video_ink(cx, cy, size, width=2.0):
    """The website's video-camera icon (drawn on a 24-unit grid), size px
    wide and centred on (cx, cy): a function (x, y) -> how much ink."""
    k = size / 24
    ox, oy = cx - 12 * k, cy - 12 * k
    half = width * k / 2
    lens = ((16, 13), (21.2, 16.5), (22, 16.1), (22, 7.9), (21.2, 7.5), (16, 10.5))
    segs = tuple((a[0], a[1], b[0], b[1]) for a, b in zip(lens, lens[1:]))

    def ink(x, y):
        gx, gy = (x - ox) / k, (y - oy) / k
        if not (-1 < gx < 25 and 3 < gy < 21):
            return 0.0
        d = abs(_rr_sdf(gx, gy, 2, 6, 16, 18, 2))
        for s in segs:
            d = min(d, _seg_dist(gx, gy, *s))
        return _stroke(half, d, k)
    return ink


def check_ink(cx, cy, size, width=2.0):
    """The website's tick-in-a-circle icon, as video_ink draws its camera."""
    k = size / 24
    ox, oy = cx - 12 * k, cy - 12 * k
    half = width * k / 2

    def ink(x, y):
        gx, gy = (x - ox) / k, (y - oy) / k
        d = min(abs(math.hypot(gx - 12, gy - 12) - 10),
                _seg_dist(gx, gy, 9, 12, 11, 14), _seg_dist(gx, gy, 11, 14, 15, 10))
        return _stroke(half, d, k)
    return ink


class Shape:
    """A rounded rectangle painted on a Scene: a pane of glass, a text box,
    a chip, an icon.

    fill    (rgb, alpha) laid over what is beneath, or a function (x, y) ->
            (rgb, alpha). frost: see what is beneath as frosted glass does.
    line    a 1 px border (rgb, alpha); hi: light along the top edge.
    shadow  (dy, blur, spread, rgb, alpha), as CSS box-shadow.
    ring    (width, rgb, alpha): an outline around the outside.
    ink     (rgb, function (x, y) -> amount): strokes on top, e.g. an icon,
            within ink_box (or anywhere, with no ink_box).
    own     painted whole, pixel by pixel, in a picture of its own, for parts
            that change as they are used. Any other shape is part of the
            broad painting, so its box must lie on that painting's grid.
    solid   the fill hides what is beneath, so the middle is quick to paint.
    """

    def __init__(self, box, r, fill=None, line=None, hi=None, shadow=None, ring=None,
                 frost=False, ink=None, ink_box=None, own=False, solid=False, reach=0,
                 tag=None):
        self.box = box = tuple(int(v) for v in box)
        self.r = r
        self.fill, self.line, self.hi, self.shadow, self.ring = fill, line, hi, shadow, ring
        self.frost, self.ink, self.ink_box = frost, ink, ink_box
        self.own, self.solid, self.tag = own, solid, tag
        self.bright = 1.0             # >1: lit, as the website's buttons under the mouse
        self.opacity = 1.0            # <1: faded, as a button that can't be pressed
        self.owner = None             # a GlassField or GlassButton that paints it
        x1, y1, x2, y2 = box
        self.cx, self.cy = (x1 + x2) / 2, (y1 + y2) / 2
        self.hx, self.hy = (x2 - x1) / 2 - r, (y2 - y1) / 2 - r
        self.margin = m = 1 + max(reach, ring[0] if ring else 0)
        rx1, ry1, rx2, ry2 = x1 - m, y1 - m, x2 + m, y2 + m
        if shadow:
            dy, blur, spread = shadow[:3]
            self.sig = max(.5, blur / 2) * math.sqrt(2)
            self.sx1, self.sx2 = x1 - spread, x2 + spread
            self.sy1, self.sy2 = y1 - spread + dy, y2 + spread + dy
            m = 1.5 * blur
            rx1, ry1 = min(rx1, self.sx1 - m), min(ry1, self.sy1 - m)
            rx2, ry2 = max(rx2, self.sx2 + m), max(ry2, self.sy2 + m)
            self._gx, self._gy = {}, {}
        self.rx1, self.ry1, self.rx2, self.ry2 = rx1, ry1, rx2, ry2   # all it touches

    def sdf(self, x, y):
        qx = abs(x - self.cx) - self.hx
        qy = abs(y - self.cy) - self.hy
        if qx > 0 and qy > 0:
            return math.sqrt(qx * qx + qy * qy) - self.r
        return (qx if qx > qy else qy) - self.r

    def _shade(self, x, y):
        """How much shadow falls at (x, y): a blurred rectangle, worked out
        across and down separately, and remembered."""
        gx = self._gx.get(x)
        if gx is None:
            gx = self._gx[x] = .5 * (math.erf((self.sx2 - x) / self.sig)
                                     - math.erf((self.sx1 - x) / self.sig))
        gy = self._gy.get(y)
        if gy is None:
            gy = self._gy[y] = .5 * (math.erf((self.sy2 - y) / self.sig)
                                     - math.erf((self.sy1 - y) / self.sig))
        return gx * gy

    def row(self, y):
        """What the broad painting needs of this shape along row y, worked out
        once: (shape, its qy, its tint as (frost, keep, add r, g, b), its
        shadow's share down here). The tint is None when it changes along
        the row or hides what is beneath."""
        tint = None
        f = self.fill
        if not self.own and f is not None and (not callable(f) or getattr(f, "rows", False)):
            rgb, a = f(0, y) if callable(f) else f
            if a < 1:
                tint = (self.frost, 1 - a, a * rgb[0], a * rgb[1], a * rgb[2])
        gy = None
        if self.shadow:
            gy = self._gy.get(y)
            if gy is None:
                gy = self._gy[y] = .5 * (math.erf((self.sy2 - y) / self.sig)
                                         - math.erf((self.sy1 - y) / self.sig))
        return self, abs(y - self.cy) - self.hy, tint, gy

    def _fill(self, c, x, y):
        f = self.fill
        if f is None:
            return c
        rgb, a = f(x, y) if callable(f) else f
        if a >= 1:
            return rgb
        return _mix(_saturate(c) if self.frost else c, rgb, a)

    def broad(self, c, x, y):
        """paint(), for the broad painting: without the edge details, which
        are painted pixel by pixel afterwards, and of an own shape only its
        shadow, since it covers itself with a picture of its own."""
        cov = 0.0 if self.own else _cov(self.sdf(x, y))
        if cov >= 1:
            return self._fill(c, x, y)
        out = c
        if self.shadow:
            s = self._shade(x, y)
            if s > .001:
                out = _mix(c, self.shadow[3], self.shadow[4] * s)
        return out if cov <= 0 else _mix(out, self._fill(c, x, y), cov)

    def paint(self, c, x, y):
        """The colour of the pixel centred on (x, y) once this shape is laid
        over colour c."""
        d = self.sdf(x, y)
        cov = _cov(d)
        out = c
        if cov < 1:
            if self.shadow:
                s = self._shade(x, y)
                if s > .001:
                    out = _mix(out, self.shadow[3], self.shadow[4] * s)
            if self.ring:
                w, rgb, a = self.ring
                rc = _cov(d - w)
                if rc > cov:
                    out = _mix(out, rgb, a * (rc - cov) / (1 - cov))
            if cov <= 0:
                return out
        col = self._fill(c, x, y)
        if d > -2.5:
            if self.hi and y - self.box[1] < self.r + 2:
                # CSS "inset 0 1px 0": inside the border, the strip the shape
                # leaves when moved down a pixel.
                hb = _cov(d + 1) - _cov(self.sdf(x, y - 1) + 1)
                if hb > 0:
                    col = _mix(col, self.hi[0], self.hi[1] * min(1.0, hb / cov))
            if self.line:
                band = cov - _cov(d + 1)
                if band > 0:
                    col = _mix(col, self.line[0], self.line[1] * min(1.0, band / cov))
        if self.ink:
            k = self.ink[1](x, y)
            if k > 0:
                col = _mix(col, self.ink[0], k)
        if self.bright != 1:
            b = self.bright
            col = (min(255.0, col[0] * b), min(255.0, col[1] * b), min(255.0, col[2] * b))
        k = cov * self.opacity
        return col if k >= 1 else _mix(out, col, k)

    def span(self, y, inset=2.5):
        """The stretch of row y deeper inside this shape than `inset`, clear
        of its edge details: (from x, to x), or None."""
        if self.hi and y - self.box[1] < 3:
            return None
        ri = self.r - inset
        qy = abs(y - self.cy) - self.hy
        if qy <= 0 and ri >= 0:
            half = self.hx + ri
        elif 0 < qy <= ri:
            half = self.hx + math.sqrt(ri * ri - qy * qy)
        else:
            return None
        return (self.cx - half, self.cx + half) if half > 0 else None

    def quick(self, scene, margin=1):
        """For Scene.picture: a fast colour for pixels away from this shape's
        edge. Inside a solid own shape: its fill; outside one, beyond its
        ring, the broad painting, which leaves it out. Inside or outside any
        other: the broad painting, once far enough from the edge that its
        coarse points (up to 3 px away) fall on the same side. None: work the
        pixel out."""
        ib = self.ink_box
        ink = self.ink[1] if self.ink else None

        def at(x, y):
            d = self.sdf(x, y)
            if self.own:
                if d > margin - .5:     # beyond its ring: the broad painting leaves it out
                    return scene.block(x, y)
                if ink and ink(x, y) > 0:
                    return None
                if self.fill is None:   # an icon: away from its strokes, nothing to see
                    return scene.block(x, y)
                if d < -2.5 and self.solid and self.opacity >= 1:
                    col = self._fill(None, x, y)
                    b = self.bright
                    return col if b == 1 else (min(255.0, col[0] * b), min(255.0, col[1] * b),
                                               min(255.0, col[2] * b))
                return None
            if ib and ib[0] <= x < ib[2] and ib[1] <= y < ib[3] and ink(x, y) > 0:
                return None
            if -3.5 <= d <= 3.5:
                return None
            return scene.block(x, y)
        return at

    def memo_key(self, x, y, step=GLASS_STEP):
        """Along the straight stretches of this shape's edge the colour
        changes too slowly to see over a few pixels: one worked-out pixel
        stands for `step` of them. A key for those pixels, or None."""
        if self.ink:
            return None
        if abs(x - self.cx) - self.hx <= -2:          # the top or bottom edge
            return 0, int(x) // step, y
        if abs(y - self.cy) - self.hy <= -2:          # a side
            return 1, x, int(y) // step
        return None

    def parts(self, step=GLASS_STEP):
        """What to paint pixel by pixel, as (box, stride across, stride down).
        An own shape: all of it. Any other: its corners and its 1-2 px edges,
        which the broad painting can't show, the straight ones worked out
        every `step` px, as the broad painting is."""
        x1, y1, x2, y2 = self.box
        if self.own:
            m = self.margin
            return [((x1 - m, y1 - m, x2 + m, y2 + m), 1, 1)]
        k = -(-(int(math.ceil(self.r)) + 2) // step) * step
        out = [((x1, y1, x1 + k, y1 + k), 1, 1), ((x2 - k, y1, x2, y1 + k), 1, 1),
               ((x1, y2 - k, x1 + k, y2), 1, 1), ((x2 - k, y2 - k, x2, y2), 1, 1)]
        if x2 - x1 > 2 * k:
            out += [((x1 + k, y1, x2 - k, y1 + 2), step, 1),
                    ((x1 + k, y2 - 1, x2 - k, y2), step, 1)]
        if y2 - y1 > 2 * k:
            out += [((x1, y1 + k, x1 + 1, y2 - k), 1, step),
                    ((x2 - 1, y1 + k, x2, y2 - k), 1, step)]
        if self.ink_box:
            out.append((self.ink_box, 1, 1))
        return out


class Scene:
    """A painted backdrop, w × h, with Shapes laid on it back to front.
    orbs: lights, as CSS radial-gradient: (x, y, rx, ry, stop, rgb, alpha)."""

    def __init__(self, w, h, base=BG, orbs=()):
        self.w, self.h = w, h
        self.base = _rgb(base)
        self.orbs = orbs
        self.shapes = []
        self.low = None               # the broad painting: (width, step, values)

    def add(self, shape):
        self.shapes.append(shape)
        return shape

    def ground(self, x, y):
        c = self.base
        for cx, cy, rx, ry, stop, rgb, a in self.orbs:
            dx, dy = (x - cx) / rx, (y - cy) / ry
            t = math.sqrt(dx * dx + dy * dy) / stop
            if t < 1:
                c = _mix(c, rgb, a * (1 - t))
        return c

    def at(self, x, y, shapes=None):
        """The colour of the pixel centred on (x, y)."""
        c = self.ground(x, y)
        for s in self.shapes if shapes is None else shapes:
            if s.rx1 <= x < s.rx2 and s.ry1 <= y < s.ry2:
                c = s.paint(c, x, y)
        return c

    def block(self, x, y):
        """The broad painting's colour at (x, y)."""
        lw, step, vals = self.low
        i = ((int(y) // step) * lw + int(x) // step) * 3
        return vals[i], vals[i + 1], vals[i + 2]

    @staticmethod
    def _image(w, h, vals):
        return tk.PhotoImage(data=b"P6\n%d %d\n255\n" % (w, h) + bytes(vals), format="PPM")

    def backdrop(self, step=GLASS_STEP):
        """The broad painting: the whole scene, worked out every `step` px
        without edge details, and enlarged. Its sums are written out here
        rather than calling paint(): there are tens of thousands of points."""
        lw, lh = -(-self.w // step), -(-self.h // step)
        vals = []
        put, sqrt = vals.extend, math.sqrt
        (a0, a1, a2), (b0, b1, b2), (c0, c1, c2) = SAT
        for j in range(lh):
            y = j * step + step / 2
            orbs = [(cx, rx, ((y - cy) / ry) ** 2, stop, rgb, a)
                    for cx, cy, rx, ry, stop, rgb, a in self.orbs]
            rows = [s.row(y) for s in self.shapes if s.ry1 <= y < s.ry2]
            # Where along the row each shape starts and stops applying.
            reach = [(max(0, math.ceil((s.rx1 - step / 2) / step)),
                      min(lw, math.ceil((s.rx2 - step / 2) / step))) for s, _, _, _ in rows]
            cuts = sorted({0, lw, *(v for pair in reach for v in pair if 0 <= v <= lw)})
            stretches = []
            for p, q in zip(cuts, cuts[1:]):
                stretches.append((p, q, [e for e, (ia, ib) in zip(rows, reach)
                                         if ia <= p and q <= ib]))
            for i, active in ((i, act) for p, q, act in stretches for i in range(p, q)):
                x = i * step + step / 2
                r, g, b = self.base
                for cx, rx, dy2, stop, (lr, lg, lb), a in orbs:
                    dx = (x - cx) / rx
                    t = sqrt(dx * dx + dy2) / stop
                    if t < 1:
                        k = a * (1 - t)
                        r, g, b = r + (lr - r) * k, g + (lg - g) * k, b + (lb - b) * k
                for s, qy, tint, gy in active:
                    if s.own:
                        d = 1.0                     # its own picture covers it
                    else:
                        qx = abs(x - s.cx) - s.hx
                        d = (sqrt(qx * qx + qy * qy) if qx > 0 and qy > 0
                             else qx if qx > qy else qy) - s.r
                    if d <= -.5 and tint:
                        frost, keep, ar, ag, ab = tint
                        if frost:
                            r, g, b = (a0 * r + a1 * g + a2 * b, b0 * r + b1 * g + b2 * b,
                                       c0 * r + c1 * g + c2 * b)
                            r = 0.0 if r < 0 else 255.0 if r > 255 else r
                            g = 0.0 if g < 0 else 255.0 if g > 255 else g
                            b = 0.0 if b < 0 else 255.0 if b > 255 else b
                        r, g, b = r * keep + ar, g * keep + ag, b * keep + ab
                    elif d >= .5:
                        if gy:
                            gx = s._gx.get(x)
                            if gx is None:
                                gx = s._gx[x] = .5 * (math.erf((s.sx2 - x) / s.sig)
                                                      - math.erf((s.sx1 - x) / s.sig))
                            k = gx * gy
                            if k > .001:
                                (lr, lg, lb), k = s.shadow[3], s.shadow[4] * k
                                r, g, b = r + (lr - r) * k, g + (lg - g) * k, b + (lb - b) * k
                    else:
                        r, g, b = s.broad((r, g, b), x, y)
                put((int(r + .5), int(g + .5), int(b + .5)))
        self.low = (lw, step, vals)
        img = self._image(lw, lh, vals)
        return img.zoom(step) if step > 1 else img

    def picture(self, box, quick=None, sx=1, sy=1, solid=None):
        """The part of the scene in box, worked out pixel by pixel (or every
        sx across, sy down, and enlarged). quick(x, y): a faster answer
        where it has one. solid: a solid own shape, whose middle is filled a
        run of pixels at a time."""
        x1, y1, x2, y2 = box
        shapes = [s for s in self.shapes
                  if s.rx1 < x2 and s.rx2 > x1 and s.ry1 < y2 and s.ry2 > y1]
        xs = [x1 + i + sx / 2 for i in range(0, x2 - x1, sx)]
        ys = [y1 + j + sy / 2 for j in range(0, y2 - y1, sy)]
        fill_runs = solid is not None and solid.opacity >= 1 and not solid.ink
        vals = []
        put = vals.extend
        memo = {}

        def one(x, y, row):
            c = quick(x, y) if quick else None
            if c is None:
                key = solid.memo_key(x, y) if solid is not None else None
                c = memo.get(key) if key else None
                if c is None:
                    c = self.at(x, y, row)
                    if key:
                        memo[key] = c
            put((int(c[0] + .5), int(c[1] + .5), int(c[2] + .5)))

        for y in ys:
            row = [s for s in shapes if s.ry1 <= y < s.ry2]
            run = solid.span(y) if fill_runs else None
            if run is None:
                for x in xs:
                    one(x, y, row)
                continue
            ia = max(0, min(len(xs), math.ceil(run[0] - x1 - sx / 2)))
            ib = max(ia, min(len(xs), math.floor(run[1] - x1 - sx / 2) + 1))
            for x in xs[:ia]:
                one(x, y, row)
            f, b = solid.fill, solid.bright
            if callable(f):
                for x in xs[ia:ib]:
                    c = f(x, y)[0]
                    put((int(min(255.0, c[0] * b) + .5), int(min(255.0, c[1] * b) + .5),
                         int(min(255.0, c[2] * b) + .5)))
            else:
                c = f[0]
                put((int(min(255.0, c[0] * b) + .5), int(min(255.0, c[1] * b) + .5),
                     int(min(255.0, c[2] * b) + .5)) * (ib - ia))
            for x in xs[ib:]:
                one(x, y, row)
        img = self._image(len(xs), len(ys), vals)
        return img.zoom(sx, sy) if sx > 1 or sy > 1 else img

    def paint_on(self, cv, keep, background=None):
        """Put the scene on canvas cv. keep: a list to hold the pictures,
        which tkinter would otherwise drop."""
        img = self.backdrop()  # Also prepares the glass sampling grid.
        if background is not None:
            img = background
        keep.append(img)
        cv.create_image(0, 0, image=img, anchor="nw")
        for s in self.shapes:
            if s.owner:                       # it paints itself, as it changes
                s.owner.draw()
                continue
            quick = s.quick(self)
            for (x1, y1, x2, y2), sx, sy in s.parts():
                x1, y1, x2, y2 = max(0, x1), max(0, y1), min(self.w, x2), min(self.h, y2)
                if x2 > x1 and y2 > y1:
                    img = self.picture((x1, y1, x2, y2), quick, sx, sy)
                    keep.append(img)
                    cv.create_image(x1, y1, image=img, anchor="nw",
                                    tags=(s.tag,) if s.tag else ())


def brand_mark(box, glow=True):
    """The website's brand mark: a video camera on a blue gradient square."""
    x1, y1, x2, y2 = box
    size = x2 - x1
    return Shape(box, size * 12 / 42, fill=opaque(linear(box, 135, BRAND_STOPS)),
                 hi=((255, 255, 255), .3), own=True, solid=True,
                 shadow=(10, 24, -10, (37, 99, 235), .9) if glow else None,
                 ink=((255, 255, 255), video_ink((x1 + x2) / 2, (y1 + y2) / 2, size * .52)))


class GlassField:
    """A text box on painted glass, as the website's: a tk.Entry on a rounded
    well that brightens softly under the mouse and, while typing, eases into
    blue with a ring around it."""

    STEPS = 4                       # in-between pictures of each change

    def __init__(self, cv, show=None):
        self.cv = cv
        self.entry = tk.Entry(cv, show=show, relief="flat", bd=0, highlightthickness=0,
                              fg="#e8eef9", insertbackground=INK, insertwidth=2,
                              font=F_INPUT, selectbackground=PRIMARY,
                              selectforeground="#ffffff")
        self.hover = self.focus = False
        self.h = self.f = 0.0       # how lit it looks, 0 to 1: under the mouse, typing
        self.scene = self.shape = self.item = self.shown = None
        self.cache = {}
        self.entry.bind("<FocusIn>", lambda _e: self.set(focus=True), add="+")
        self.entry.bind("<FocusOut>", lambda _e: self.set(focus=False), add="+")

    def attach(self, scene, box):
        """Lay the field on scene at box, before the scene is painted."""
        self.scene, self.cache, self.shown = scene, {}, None
        under = scene.at((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        # Opaque, the colour the website's see-through field has here, so the
        # Entry, which can't be see-through, matches it exactly.
        self.rest = _mix(under, *FIELD)
        self.lit = _mix(under, *FIELD_ON)
        self.shape = scene.add(Shape(box, 10, own=True, solid=True, reach=FIELD_RING[0]))
        self.shape.owner = self

    def contains(self, x, y):
        x1, y1, x2, y2 = self.shape.box if self.shape else (0, 0, 0, 0)
        return x1 <= x < x2 and y1 <= y < y2

    def _key(self, h, f):
        n = self.STEPS
        h, f = round(h * n) / n, round(f * n) / n
        return (0.0 if f >= 1 else h), f          # fully lit, the mouse makes no difference

    def _look(self, key):
        """The picture for a look (h, f), how far it reaches beyond the
        field (further with its ring), and the field's colour."""
        if key not in self.cache:
            h, f = key
            s = self.shape
            fill = _mix(self.rest, self.lit, f)
            (lc, la), (hc, ha) = FIELD_LINE, FIELD_LINE_H
            rgb, a = _mix(lc, hc, h), la + (ha - la) * h
            s.fill = fill, 1.0
            s.line = _mix(rgb, SKY, f), a + (1 - a) * f
            w, ring, ra = FIELD_RING
            s.ring = (w, ring, ra * f) if f > 0 else None
            m = 1 + (w if f > 0 else 0)
            x1, y1, x2, y2 = s.box
            img = self.scene.picture((x1 - m, y1 - m, x2 + m, y2 + m), s.quick(self.scene, m),
                                     solid=s)
            self.cache[key] = img, m, _hex(fill)
        return self.cache[key]

    def warm_jobs(self):
        """Work to do while nothing else is: the in-between pictures, so the
        first change is as smooth as the rest."""
        n = self.STEPS
        keys = [(0.0, i / n) for i in range(1, n + 1)] + [(i / n, 0.0) for i in range(1, n + 1)]
        return [lambda k=k: self._look(k) for k in keys]

    def _show(self):
        key = self._key(self.h, self.f)
        if key == self.shown or self.item is None:
            return
        img, m, bg = self._look(key)
        self.cv.itemconfigure(self.item, image=img)
        self.cv.coords(self.item, self.shape.box[0] - m, self.shape.box[1] - m)
        self.entry.configure(bg=bg)
        self.shown = key

    def draw(self):
        x1, y1, x2, y2 = self.shape.box
        self.h, self.f = float(self.hover), float(self.focus)
        self.shown = self._key(self.h, self.f)
        img, m, bg = self._look(self.shown)
        self.item = self.cv.create_image(x1 - m, y1 - m, anchor="nw", image=img)
        self.entry.configure(bg=bg)
        self.cv.create_window(x1 + 14, (y1 + y2) // 2, anchor="w", window=self.entry,
                              width=x2 - x1 - 28, height=line_height(F_INPUT) + 2)

    def set(self, hover=None, focus=None):
        old = (self.hover, self.focus)
        if hover is not None:
            self.hover = hover
        if focus is not None:
            self.focus = focus
        if old == (self.hover, self.focus):
            return
        if self.item is None:
            self.h, self.f = float(self.hover), float(self.focus)
            return
        h0, f0, h1, f1 = self.h, self.f, float(self.hover), float(self.focus)

        def step(e):
            self.h, self.f = h0 + (h1 - h0) * e, f0 + (f1 - f0) * e
            self._show()
        tween(self.cv, (id(self), "look"), .2, step)


class GlassButton:
    """The website's blue gradient button, painted on glass. It glows softly
    under the mouse; while it can't be pressed (signing in) it fades and its
    label breathes. Has Btn's set_text and set_enabled."""

    STEPS = 4

    def __init__(self, cv, text, command):
        self.cv, self.text, self.command = cv, text, command
        self.enabled, self.hover = True, False
        self.b, self.o = 0.0, 1.0       # 0 to 1: its glow under the mouse; how pressable it looks
        self.wave = 0.0                 # the label's breath, 0 to 1
        self.breathing = False
        self.scene = self.shape = self.item = self.label = self.shown = None
        self.cache = {}

    def attach(self, scene, box):
        self.scene, self.cache, self.shown = scene, {}, None
        self.shape = scene.add(Shape(box, 11, fill=opaque(linear(box, 135, BTN_STOPS)),
                                     hi=((255, 255, 255), .22), own=True, solid=True,
                                     shadow=(10, 28, -12, (37, 99, 235), .9)))
        self.shape.owner = self
        under = scene.at((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        self.faded = _mix(under, (255, 255, 255), .5)

    def contains(self, x, y):
        x1, y1, x2, y2 = self.shape.box if self.shape else (0, 0, 0, 0)
        return x1 <= x < x2 and y1 <= y < y2

    def _key(self):
        n = self.STEPS
        return round(self.b * n) / n, round(self.o * n) / n

    def _look(self, key):
        if key not in self.cache:
            b, o = key
            s = self.shape
            s.bright, s.opacity = 1 + .1 * b, .5 + .5 * o
            ((box, _, _),) = s.parts()
            self.cache[key] = self.scene.picture(box, s.quick(self.scene, s.margin), solid=s)
        return self.cache[key]

    def warm_jobs(self):
        n = self.STEPS
        keys = [(i / n, 1.0) for i in range(1, n + 1)] + [(0.0, i / n) for i in range(n)]
        return [lambda k=k: self._look(k) for k in keys]

    def _ink(self):
        k = self.o + (1 - self.o) * .45 * self.wave
        return _hex(_mix(self.faded, (255, 255, 255), k))

    def _show(self):
        if self.item is None:
            return
        key = self._key()
        if key != self.shown:
            self.cv.itemconfigure(self.item, image=self._look(key))
            self.shown = key
        self.cv.itemconfigure(self.label, text=self.text, fill=self._ink())

    def draw(self):
        x1, y1, x2, y2 = self.shape.box
        m = self.shape.margin
        self.b, self.o = float(self.hover and self.enabled), float(self.enabled)
        self.shown = self._key()
        self.item = self.cv.create_image(x1 - m, y1 - m, anchor="nw", image=self._look(self.shown))
        self.label = self.cv.create_text((x1 + x2) // 2, (y1 + y2) // 2, text=self.text,
                                         font=F_BTN, fill=self._ink())

    def _go(self):
        """Ease towards the look of the button's state."""
        b0, o0 = self.b, self.o
        b1, o1 = float(self.hover and self.enabled), float(self.enabled)
        if self.item is None:
            self.b, self.o = b1, o1
            return

        def step(e):
            self.b, self.o = b0 + (b1 - b0) * e, o0 + (o1 - o0) * e
            self._show()
        tween(self.cv, (id(self), "look"), .18 if o0 == o1 else .26, step)

    def _breathe(self, n=0):
        if self.enabled or self.item is None:
            self.breathing, self.wave = False, 0.0
            return
        self.wave = (1 - math.cos(n * math.pi / 12)) / 2        # in and out every 1.2 s
        try:
            self.cv.itemconfigure(self.label, fill=self._ink())
        except tk.TclError:
            self.breathing = False
            return
        self.cv.after(50, self._breathe, n + 1)

    def set_hover(self, on):
        if on != self.hover:
            self.hover = on
            self._go()

    def click(self):
        if self.enabled and self.command:
            self.command()

    def set_text(self, t):
        self.text = t
        if self.label is not None:
            try:
                self.cv.itemconfigure(self.label, text=t)
            except tk.TclError:
                pass

    def set_enabled(self, on):
        if on == self.enabled:
            return
        self.enabled = on
        self._go()
        if not on and not self.breathing and ANIMATE:
            self.breathing = True
            self._breathe()


class CanvasNote:
    """Text on a canvas, changed as a Label's is: configure(text=...), and
    fading in when it changes. With no text it shows a quiet hint instead.
    Two lines at most."""

    def __init__(self, cv, hint="", font=F_SM):
        self.cv, self.hint, self.font = cv, hint, font
        self.text, self.item, self.under = "", None, None

    def place(self, x, y, width, under=None):
        """Put it at (x, y) over colour `under` (where it fades in from)."""
        self.under = under
        self.item = self.cv.create_text(x, y, anchor="n", width=width, justify="center",
                                        font=self.font)
        self._show()
        return self.item

    def configure(self, text=None, **_kw):
        if text is not None:
            self.text = str(text)
            self._show(fade=True)

    config = configure

    def _show(self, fade=False):
        if self.item is None:
            return
        cv, t = self.cv, self.text or self.hint
        colour = BAD if self.text else FAINT
        try:
            cv.itemconfigure(self.item, text=t, fill=colour)
            room = 2 * line_height(self.font) + 2
            while " " in t:
                x1, y1, x2, y2 = cv.bbox(self.item)
                if y2 - y1 <= room:
                    break
                t = t.rsplit(" ", 1)[0]
                cv.itemconfigure(self.item, text=t + "…")
        except tk.TclError:
            return
        if fade and self.under:
            under, target, item = self.under, _rgb(colour), self.item
            tween(cv, (id(self), "fade"), .3,
                  lambda e: cv.itemconfigure(item, fill=_hex(_mix(under, target, e))))


class VideoView(tk.Canvas):
    """Where video shows. Until a picture arrives it is navy with a faint line
    drawing of a room, as the website's camera tiles are, and a message in the
    middle. Small dark chips can sit in its corners: state, name, time."""

    # The drawing, on the website's 160 × 90 grid, stretched to fit.
    ART_LINES = ((0, 0, 62, 31), (160, 0, 98, 31), (0, 90, 62, 49), (160, 90, 98, 49),
                 (30, 90, 69, 49), (130, 90, 91, 49), (80, 90, 80, 49),
                 (17, 78, 143, 78), (35, 66, 125, 66), (48, 58, 112, 58),
                 (56, 53, 104, 53), (0, 30, 62, 40), (160, 30, 98, 40))

    def __init__(self, parent, w=320, h=180, font=F_SM, chip_font=F_CHIP):
        super().__init__(parent, width=w, height=h, bg=VIDEO, highlightthickness=0, bd=0)
        self.w, self.h = w, h
        self.chip_font = chip_font
        self.chips = {}           # corner -> (text, colour, font)
        self.showing = False      # video, rather than the drawing and a message
        self.img = self.create_image(w // 2, h // 2, anchor="center", state="hidden")
        self.msg = self.create_text(w // 2, h // 2, text="", fill=VIDEO_T, font=font,
                                    justify="center", width=max(100, w - 32))
        self._draw_art()
        self.bind("<Configure>", self._resized)

    def _draw_art(self):
        self.delete("art")
        sx, sy = self.w / 160, self.h / 90
        for x1, y1, x2, y2 in self.ART_LINES:
            self.create_line(x1 * sx, y1 * sy, x2 * sx, y2 * sy, fill=ART, tags="art")
        self.create_rectangle(62 * sx, 31 * sy, 98 * sx, 49 * sy, outline=ART, tags="art")
        self.tag_lower("art")
        if self.showing:
            self.itemconfigure("art", state="hidden")

    def _resized(self, e):
        if (e.width, e.height) == (self.w, self.h):
            return
        self.w, self.h = e.width, e.height
        self.coords(self.img, self.w // 2, self.h // 2)
        self.coords(self.msg, self.w // 2, self.h // 2)
        self.itemconfigure(self.msg, width=max(100, self.w - 32))
        self._draw_art()
        for corner, args in list(self.chips.items()):
            self._draw_chip(corner, *args)

    def show_text(self, text):
        self.showing = False
        self.itemconfigure(self.img, state="hidden")
        self.itemconfigure("art", state="normal")
        self.itemconfigure(self.msg, text=text, state="normal")

    def show_image(self, photo):
        self.showing = True
        self.itemconfigure(self.img, image=photo, state="normal")
        self.itemconfigure("art", state="hidden")
        self.itemconfigure(self.msg, state="hidden")

    def chip(self, corner, text, fg="#ffffff", font=None):
        """Show `text` in a small dark chip in a corner: "nw", "sw" or "se".
        No text takes the chip away."""
        font = font or self.chip_font
        if text:
            self.chips[corner] = (text, fg, font)
        else:
            self.chips.pop(corner, None)
        self._draw_chip(corner, text, fg, font)

    def _draw_chip(self, corner, text, fg, font):
        tag = "chip_" + corner
        self.delete(tag)
        if not text:
            return
        m, px, py = 8, 7, 3                   # margin from the edge, padding inside
        x = m + px if corner[1] == "w" else self.w - m - px
        y = m + py if corner[0] == "n" else self.h - m - py
        t = self.create_text(x, y, text=text, fill=fg, font=font, anchor=corner, tags=tag)
        x1, y1, x2, y2 = self.bbox(t)
        round_rect(self, x1 - px, y1 - py, x2 + px, y2 + py, 6,
                   fill=CHIP, outline=LINE, tags=tag)
        self.tag_raise(t)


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

    HEAD = 0   # the name and state are drawn on the picture, as on the website

    def __init__(self, parent, app, cam, w, h, fps, prefer_sub, on_open, subtitle=""):
        super().__init__(parent, bg=VIDEO, highlightthickness=1,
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
        self.name = cam["name"]
        self.where = subtitle     # the site's name, shown only while it fits

        self.view = VideoView(self, w, h)
        self.view.pack()
        self.img = tk.PhotoImage(width=w, height=h)
        self.view.bind("<Double-Button-1>", lambda _e: on_open(cam))
        self.view.bind("<Enter>", lambda _e: self.configure(highlightbackground=ACTIVE_L))
        self.view.bind("<Leave>", lambda _e: self.configure(highlightbackground=LINE))
        self._fit_head()
        self.set_time(datetime.now().strftime("%H:%M:%S"))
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
        self._badge("CONNECTING…", ACCENT)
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
                self.view.show_image(self.img)
                self._badge("● LIVE", LIVE)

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
        self.view.show_text(text)

    def _badge(self, text, color):
        self.view.chip("nw", text, color)

    def set_time(self, text):
        self.view.chip("se", text, "#c9d3e6", F_TIME)

    def _fit_head(self):
        """Name the camera in the bottom-left chip, with its site's name while
        all of it fits: a name cut to a letter or two reads as noise."""
        room = max(40, self.w - 110)          # the clock keeps its corner
        text = self.name
        if self.where and text_width(f"{self.name}  ·  {self.where}", F_CHIP_B) <= room:
            text = f"{self.name}  ·  {self.where}"
        self.view.chip("sw", elide(text, F_CHIP_B, room), "#ffffff", F_CHIP_B)


# ==================================================================== app
class SetupApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.alpha = 1.0
        if ANIMATE:                       # fades in once the sign-in screen is painted
            self._set_alpha(0.0)
        self.title(APP_TITLE)
        # Wide enough for the sidebar beside the form and its live preview,
        # taller when the screen allows. Never below 680: the form needs it.
        w = max(1120, min(1320, self.winfo_screenwidth() - 60))
        h = max(680, min(800, self.winfo_screenheight() - 90))
        self.geometry(f"{w}x{h}")
        self.minsize(1060, 640)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.token = None
        self.refresh_tok = None   # renews self.token, which lasts only 15 minutes
        self.auth_lock = threading.Lock()
        self.addr_lock = threading.Lock()     # one camera's scripts changed at a time
        self.user = {}
        self.dvrs = []
        self.added = []
        self.last_dvr_id = None
        self.last_channel = 0
        self.ffmpeg = None
        self.codec = None
        self.busy = False
        self.relay = PlaybackRelay(self)   # the website's playback, while signed in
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
        self.site_sel = ALL_SITES # the site picked in the Sites list
        self.sites = []           # [(site, camera count)] for the Sites list
        self.sites_total = 0
        self.content = None       # where the pages go, right of the sidebar
        self.nav = None           # the menu: a canvas, so its highlight can glide
        self.nav_y = 0.0          # where that highlight is right now
        self.nav_hover = None
        self.nav_anim = 0         # bumped to cancel a glide in progress
        self.sites_cv = None      # the Sites list, also a canvas
        self.site_hover = None
        self.page_anim = 0
        self.login_cv = None      # the sign-in screen: one canvas, painted as glass
        self.login_job = None     # a repaint waiting for the window to stop resizing
        self.login_size = None
        self.login_pics = []
        self.login_intro = False  # the next painting is the screen opening: words rise in
        self.login_gen = 0        # bumped by each painting

        self._theme()
        self._dark_title_bar()
        self.screen_login()
        self.after(4000, self._reveal)    # shown by now, whatever happens
        self.after(100, self._drain)
        self.after(1000, self._clock_tick)
        if install_folder() and build_number():
            threading.Thread(target=self._update_loop, daemon=True).start()

    def _update_loop(self):
        """Fetch new builds quietly in the background, for as long as it runs."""
        folder, current, told = install_folder(), build_number(), 0
        time.sleep(UPDATE_FIRST_S)
        while True:
            try:
                build = fetch_update(folder, current)
                if build > told:
                    told = build
                    self.log("✔ An update is ready. It will be used the next time "
                             "you open NorisVue.", "ok")
                    self.after(0, lambda: self.title(
                        f"{APP_TITLE}  —  update ready for the next time you open it"))
            except Exception:
                pass                  # offline, or the website is busy: ask again later
            time.sleep(UPDATE_EVERY_S)

    def stop_all_video(self):
        """Never leave a preview or playback ffmpeg behind."""
        self._pv_kill()
        self._grid_stop()
        self._pb_kill()

    def _on_close(self):
        # Closing ends the website's playback of this PC's cameras: say so.
        if (self.token and self.login_cv is None
                and find_local_cameras(self.relay._root())):
            keep = messagebox.askyesnocancel(
                "Close NorisVue",
                "Keep NorisVue running so playback works on the website?\n\n"
                "Yes: minimise it and keep playback working.\n"
                "No: close it. Live view and recording carry on, but footage can't "
                "be played on the website until NorisVue is opened again.")
            if keep is None:
                return
            if keep:
                if not self.busy:             # no pictures drawn for nobody
                    self.show_tab("add")
                    self.stop_preview()
                self.iconify()
                return
        self.relay.stop()
        self.stop_all_video()
        self.destroy()

    def _theme(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("N.TCombobox", fieldbackground=PANEL_2, background="#101a36",
                    foreground=TEXT, arrowcolor=ACCENT, bordercolor=LINE,
                    lightcolor=PANEL_2, darkcolor=PANEL_2, borderwidth=1,
                    insertcolor=TEXT, selectbackground=PANEL_2, selectforeground=TEXT)
        s.map("N.TCombobox",
              fieldbackground=[("disabled", SIDEBAR), ("readonly", PANEL_2)],
              foreground=[("disabled", FAINT), ("readonly", TEXT)],
              background=[("pressed", ACTIVE), ("active", "#18264d")],
              bordercolor=[("focus", ACCENT), ("active", LINE_2)],
              lightcolor=[("focus", PANEL_2)], darkcolor=[("focus", PANEL_2)],
              selectbackground=[("readonly", PANEL_2)],
              selectforeground=[("readonly", TEXT)],
              arrowcolor=[("disabled", FAINT)])
        # The list a combobox drops down.
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", PRIMARY)
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.option_add("*TCombobox*Listbox.font", "{Segoe UI} 10")
        self.option_add("*TCombobox*Listbox.relief", "flat")
        s.configure("N.Vertical.TScrollbar", background="#1c2a52", troughcolor=PANEL_2,
                    bordercolor=PANEL_2, arrowcolor=MUTED, lightcolor="#1c2a52",
                    darkcolor="#1c2a52", gripcount=0, arrowsize=12)
        s.map("N.Vertical.TScrollbar", background=[("active", "#26386b")])

    def _dark_title_bar(self):
        """A dark title bar to match, on Windows 10 and 11 where supported."""
        try:
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            # Dark mode (its id differs between Windows 10 builds), then the
            # caption colour on Windows 11: BG as 0x00BBGGRR.
            for attr, value in ((20, 1), (19, 1), (35, 0x001D0D07)):
                v = ctypes.c_int(value)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
        except Exception:
            pass

    # ---------- soft changes of screen
    def _set_alpha(self, a):
        self.alpha = a
        try:
            self.attributes("-alpha", a)
        except tk.TclError:
            pass

    def _fade(self, to, dur, done=None):
        """Fade the whole window to opacity `to`."""
        start = self.alpha
        tween(self, "window", dur, lambda e: self._set_alpha(start + (to - start) * e), done)

    def _reveal(self):
        """Fade the window back in, unless it is on its way out."""
        if self.alpha < 1 and "window" not in _TWEENS:
            self._fade(1.0, .32)

    def _switch(self, build):
        """Change screens softly: fade out, build the next, fade back in.
        The sign-in screen fades itself in once it is painted."""
        def swap():
            build()
            if self.login_cv is None:
                self.update_idletasks()
                self._reveal()
        self._fade(0.0, .16, swap)

    def _clock_tick(self):
        """The time in the corner of every camera tile, once a second."""
        now = datetime.now()
        for t in self.grid_tiles:
            try:
                t.set_time(f"{now:%H:%M:%S}")
            except tk.TclError:
                pass
        self.after(1000 - now.microsecond // 1000, self._clock_tick)

    def _brand(self, parent, sub=""):
        """The brand mark and name, with a line beneath."""
        bg = parent.cget("bg")
        logo(parent, 40).pack(side="left")
        words = tk.Frame(parent, bg=bg)
        words.pack(side="left", padx=(12, 0))
        tk.Label(words, text="NorisVue", bg=bg, fg=HEADING,
                 font=("Segoe UI Semibold", 13)).pack(anchor="w")
        if sub:
            tk.Label(words, text=elide(sub, F_SM, 150), bg=bg, fg=MUTED,
                     font=F_SM).pack(anchor="w")

    def _credit(self, parent, wrap=200):
        """The attribution: quiet, but on every screen."""
        bg = parent.cget("bg")
        made, _, who = CREDIT.rpartition(" by ")
        row = tk.Frame(parent, bg=bg)
        row.pack(anchor="w")
        if made:
            tk.Label(row, text=f"{made} by", bg=bg, fg=FAINT, font=F_CREDIT,
                     padx=0).pack(side="left")
            tk.Label(row, text=who, bg=bg, fg=ACCENT, font=F_CREDIT_B,
                     padx=0).pack(side="left", padx=(3, 0))
        else:
            tk.Label(row, text=CREDIT, bg=bg, fg=FAINT, font=F_CREDIT,
                     padx=0).pack(side="left")
        for text in (COPYRIGHT, PRODUCT):
            tk.Label(parent, text=text, bg=bg, fg=FAINT, font=F_CREDIT, padx=0,
                     justify="left", anchor="w", wraplength=wrap).pack(anchor="w")

    def _clear(self):
        self.stop_all_video()
        self.pv_box = None
        self.grid_area = None
        self.pb_box = None
        self.nav = None
        self.sites_cv = None
        self.login_cv = None
        if self.login_job:
            self.after_cancel(self.login_job)
            self.login_job = None
        self.login_pics = []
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
                if st2 == 401:                # another open copy may have renewed it
                    kept = load_session()
                    if kept and kept != rt:
                        rt = kept
                        st2, r2 = api("POST", "/refresh", {"refresh_token": rt})
                data = r2.get("data") or {}
                if st2 != 200 or not data.get("access_token") or self.token != token:
                    return st, resp           # expired, or signed out meanwhile
                self.token = data["access_token"]
                self.refresh_tok = data.get("refresh_token") or rt
                save_session(self.refresh_tok)
            token = self.token
        if not token:
            return st, resp
        return api(method, path, payload, token, timeout)

    # =============================================== screen 1 — sign in
    def _login_monitor(self, cv):
        # Source runs can use a project-local wheel matching this interpreter.
        if not getattr(sys, "frozen", False):
            deps = os.path.join(os.path.dirname(__file__), ".deps",
                                f"cp{sys.version_info.major}{sys.version_info.minor}")
            if os.path.isdir(deps) and deps not in sys.path:
                sys.path.append(deps)
        from PIL import Image
        with Image.open(os.path.join(os.path.dirname(__file__), "monitoring.png")) as image:
            cv.source = image.convert("RGB")
        self.monitor_box = None
        from PIL import ImageDraw, ImageTk
        # The arm stays fixed; rotate only the camera housing about its hinge.
        body = cv.source.crop((100, 0, 520, 340)).convert("RGBA")
        mask = Image.new("L", body.size)
        ImageDraw.Draw(mask).polygon([(65,143),(79,137),(105,122),(130,117),(163,121),
            (342,165),(362,177),(370,194),(364,222),(332,285),(320,296),(298,302),
            (275,301),(130,263),(100,249),(82,226),(73,195),(65,190)],fill=255)
        body.putalpha(mask)
        wall = ImageDraw.Draw(cv.source)
        for x in range(162,493):
            t = 1-abs(x-327)/166
            wall.line((x,94 if x>214 else 192,x,322),fill=(7+int(12*t),19+int(17*t),30+int(21*t)))
        wall.rectangle((165,137,214,192),fill=(90,108,127))
        phase = angle = target = 0
        last = None

        def follow(event):
            nonlocal target
            x = (event.x_root-cv.winfo_rootx()) / max(1,cv.winfo_width())
            y = (event.y_root-cv.winfo_rooty()) / max(1,cv.winfo_height())
            target = max(-12,min(6,12*y-6*x-6))

        cv.bind("<Motion>", follow, add="+")
        for field in self.login_fields:
            field.entry.bind("<Motion>", follow, add="+")

        def animate():
            nonlocal phase, angle, last
            if self.login_cv is not cv:
                return
            if self.monitor_box and cv.winfo_ismapped():
                x, y, w, h = self.monitor_box
                phase += .045
                angle += (target-angle)*.35
                key = (round(angle*2)/2, w, h)
                if last != key or not cv.find_withtag("housing"):
                    scale = w/1536
                    sprite = body.rotate(-key[0], resample=Image.Resampling.BICUBIC, center=(80,166))
                    cv.housing = ImageTk.PhotoImage(sprite.resize((round(420*scale), round(340*scale))),master=cv)
                    cv.delete("housing")
                    cv.create_image(x+100*scale,y,image=cv.housing,anchor="nw",tags="housing")
                    last = key
                cv.delete("monitor-overlay")
                color = "#65ffda"
                t = .5 + .5*math.sin(phase)
                line_y = y+h*(.40+.34*t)
                cv.create_line(x+w*.083,line_y,x+w*.51,line_y,fill="#77e3df",tags="monitor-overlay")
                for u,du in ((.348,1),(.399,-1)):
                    for v,dv in ((.48,1),(.65,-1)):
                        px,py = x+w*u,y+h*v
                        cv.create_line(px+du*6,py,px,py,px,py+dv*6,
                                       fill=color,width=2,tags="monitor-overlay")
                a = math.radians(angle)
                px = x+w*(180+212*math.cos(a)-70*math.sin(a))/1536
                py = y+h*(166+212*math.sin(a)+70*math.cos(a))/1024
                cv.create_oval(px-3,py-3,px+3,py+3,fill=color,outline="",tags="monitor-overlay")
            cv.after(50,animate)

        animate()

    def screen_login(self):
        self._clear()
        self.logbox = None
        self.status_lbl = None

        # One canvas, painted as glass (see "glass" above). Its parts are laid
        # out and painted once the window has a size, and again when it changes.
        cv = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        cv.pack(fill="both", expand=True)
        self.login_cv = cv
        self.login_size = None
        self.login_intro = True
        self.login_fields = (GlassField(cv), GlassField(cv, show="•"))
        self.in_email, self.in_pass = (f.entry for f in self.login_fields)
        self.in_pass.bind("<Return>", lambda _e: self.do_login())
        self.login_msg = CanvasNote(cv, "Use the email and password you sign in to the website with.")
        self.btn_login = GlassButton(cv, "Sign in", self.do_login)

        cv.bind("<Configure>", self._login_resized)
        cv.bind("<Motion>", self._login_pointer)
        cv.bind("<Leave>", self._login_pointer)
        cv.bind("<Button-1>", self._login_click)
        for e in (self.in_email, self.in_pass):
            e.bind("<Enter>", self._login_pointer, add="+")
            e.bind("<Leave>", self._login_pointer, add="+")
        self.in_email.focus_set()
        self._login_monitor(cv)

    def _login_resized(self, e):
        """Paint again for the new size, once the window stops changing."""
        if (e.width, e.height) == self.login_size:
            return
        if self.login_job:
            self.after_cancel(self.login_job)
        self.login_job = self.after(20 if self.login_size is None else 150, self._login_draw)

    def _login_pointer(self, _e=None):
        """Light up the text box or button the mouse is over."""
        cv = self.login_cv
        if cv is None:
            return
        try:
            x = cv.winfo_pointerx() - cv.winfo_rootx()
            y = cv.winfo_pointery() - cv.winfo_rooty()
        except tk.TclError:
            return
        for f in self.login_fields:
            f.set(hover=f.contains(x, y))
        b = self.btn_login
        b.set_hover(b.contains(x, y))
        cursor = ("hand2" if b.hover and b.enabled else
                  "xterm" if any(f.hover for f in self.login_fields) else "")
        if cv.cget("cursor") != cursor:
            cv.configure(cursor=cursor)

    def _login_click(self, e):
        for f in self.login_fields:
            if f.contains(e.x, e.y):
                f.entry.focus_set()
                f.entry.icursor("end")
                return
        if self.btn_login.contains(e.x, e.y):
            self.btn_login.click()

    def _login_draw(self):
        """Lay out and paint the sign-in screen for the window's size."""
        self.login_job = None
        cv = self.login_cv
        if cv is None:
            return
        W, H = cv.winfo_width(), cv.winfo_height()
        if W < 200 or H < 200:
            return
        self.login_size = (W, H)
        self.login_gen += 1
        stop_tween("login-intro")
        cv.delete("all")
        keep = self.login_pics = []
        S = GLASS_STEP

        def snap(v):                  # glass panes lie on the broad painting's grid
            return int(v) // S * S

        def snap_up(v):
            return -(-int(v) // S) * S

        # The website's background: blue light from the top left, teal from
        # the bottom right, a little sky blue in the middle.
        sc = Scene(W, H, BG, orbs=(
            (-.04 * W, -.10 * H, 900, 640, .62, (37, 99, 235), .30),
            (1.04 * W, 1.08 * H, 900, 640, .62, (20, 184, 166), .17),
            (.60 * W, .40 * H, 700, 500, .70, (56, 189, 248), .07)))
        texts = []

        def text(x, y, at=None, rise=True, **kw):
            """Words, drawn last, over the glass. at: when, in seconds, they
            rise into place (or only fade in, with rise=False) as the screen opens."""
            texts.append((x, y, at, rise, kw))

        from PIL import Image, ImageTk
        ratio = max(W/cv.source.width, H/cv.source.height)
        pw, ph = math.ceil(cv.source.width*ratio), math.ceil(cv.source.height*ratio)
        ox, oy = round((pw-W)*.12), round((ph-H)*.28)
        self.monitor_box = (-ox, -oy, pw, ph)
        frame = cv.source.resize((pw, ph), Image.Resampling.LANCZOS).crop((ox,oy,ox+W,oy+H))
        shade = Image.new("L", (1, H))
        shade.putdata([int(25+175*max(0, (i/H-.75)*4)**2) for i in range(H)])
        frame.paste((3,10,26), (0,0,W,H), shade.resize((W,H)))
        backdrop = ImageTk.PhotoImage(frame, master=cv)
        pad = 20
        sy1, sy2 = pad, H-pad
        sx2 = W-max(480, int(W*.36))-pad
        ix = 36
        text(ix,H-126,text="NorisVue",font=("Segoe UI",-38,"bold"),fill="#ffffff")
        text(ix,H-38,text=CREDIT+"   |   "+COPYRIGHT,font=F_CREDIT,fill="#dce8ff")

        # ---------- right: the sign-in card ----------
        stx1, stx2 = sx2 + pad, W - pad
        stw = stx2 - stx1
        badge = "Secure access"
        bw = snap_up(12 + 16 + 7 + text_width(badge, F_PILL) + 14)
        bx, by = snap(stx2 - bw), sy1 + 4
        sc.add(Shape((bx, by, bx + bw, by + 32), 16, fill=FIELD, line=GLASS_LINE,
                     ink=(_rgb(INK), check_ink(bx + 20, by + 16, 16)),
                     ink_box=(bx + 11, by + 7, bx + 29, by + 25)))
        text(bx + 35, by + 16, .06, False, text=badge, font=F_PILL, fill=INK, anchor="w")

        lab = ("Segoe UI Semibold", 9)
        lh2, lhb, lhl, lhs = (line_height(f) for f in (F_CARD_H, F_BODY, lab, F_SM))
        cw = snap(min(440, stw - 40))
        ch = snap_up(26 + lh2 + lhb + 18 + 2 * (lhl + 6 + 46 + 16) + 4 + 46 + 12 + lhs + 24)
        tip = not is_admin()
        tip_h = 14 + 2 * lhs if tip else 0
        cx1 = snap(stx1 + (stw - cw) / 2)
        cy1 = snap(max(sy1 + 48, sy1 + (sy2 - sy1 - ch - tip_h) * .46))
        card = (cx1, cy1, cx1 + cw, cy1 + ch)
        sc.add(Shape(card, 20, fill=GLASS, frost=True, line=GLASS_LINE, hi=GLASS_HI,
                     shadow=GLASS_SHADOW))
        fx1, fx2 = cx1 + 28, cx1 + cw - 28
        y = cy1 + 26
        text(fx1, y, .1, text="Welcome back", font=F_CARD_H, fill="#e8eef9")
        y += lh2
        text(fx1, y, .15, text="Sign in with your NorisVue account.", font=F_BODY, fill=MUTED)
        y += lhb + 18
        for label, field in zip(("Email", "Password"), self.login_fields):
            text(fx1, y, .2 + .07 * (label == "Password"), False,   # just above its box: fade only
                 text=label, font=lab, fill=TEXT)
            y += lhl + 6
            field.attach(sc, (fx1, y, fx2, y + 46))
            y += 46 + 16
        y += 4
        self.btn_login.attach(sc, (fx1, y, fx2, y + 46))
        note_y = y + 46 + 12
        if tip:
            text((card[0] + card[2]) // 2, card[3] + 14, .4, anchor="n", justify="center",
                 fill=WARN, font=F_SM,
                 text="Tip · right-click the app and choose “Run as administrator”\n"
                      "so it can install what's missing")

        # ---------- paint ----------
        sc.paint_on(cv, keep, backdrop)
        intro = []                    # (item, x, y, when, rise, target colour)
        for x, y, at, rise, kw in texts:
            kw.setdefault("anchor", "nw")
            item = cv.create_text(x, y, **kw)
            if at is not None:
                intro.append((item, x, y, at, rise, _rgb(kw["fill"])))
        nx, ny = (fx1 + fx2) // 2, note_y
        item = self.login_msg.place(nx, ny, fx2 - fx1, under=sc.block(nx, ny + 6))
        intro.append((item, nx, ny, .34, False, _rgb(cv.itemcget(item, "fill"))))
        self._login_pointer()
        if self.login_intro:
            self.login_intro = False
            self._login_opening(cv, sc, intro)
        self._reveal()
        self.after(1500, self._login_warm, self.login_gen)

    def _login_opening(self, cv, sc, items):
        """As the sign-in screen opens, its words rise softly into place,
        fading in from the glass, a few at a time, as the website's do."""
        rise_px, dur = 12, .45
        W, H = sc.w, sc.h
        start = []
        for item, x, y, at, rise, target in items:
            bx1, by1, bx2, by2 = cv.bbox(item)
            under = sc.block(min(max((bx1 + bx2) // 2, 0), W - 1),
                             min(max((by1 + by2) // 2, 0), H - 1))
            cv.itemconfigure(item, fill=_hex(under))
            if rise:
                cv.move(item, 0, rise_px)
            start.append([item, at, rise, under, target, 0.0])
        total = max(at for _, at, *_ in start) + dur

        def step(t):
            now = t * total
            for st in start:
                item, at, rise, under, target, was = st
                if was >= 1 or now <= at:
                    continue
                p = ease(min(1.0, (now - at) / dur))
                cv.itemconfigure(item, fill=_hex(_mix(under, target, p)))
                if rise:
                    cv.move(item, 0, -rise_px * (p - was))
                st[5] = p
        tween(cv, "login-intro", total, step, eased=False)

    def _login_warm(self, gen, jobs=None):
        """Once the screen is still, work out the text boxes' and the button's
        in-between pictures, a few hundredths of a second at a time, so even
        their first glow is smooth."""
        if gen != self.login_gen or self.login_cv is None:
            return
        if jobs is None:
            jobs = [j for w in (*self.login_fields, self.btn_login) for j in w.warm_jobs()]
        if jobs:
            try:
                jobs.pop(0)()
            except tk.TclError:
                return
            self.after(25, self._login_warm, gen, jobs)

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
                with self.auth_lock:
                    self._signed_in(data)
                self._enter()
            else:
                msg = resp.get("message") or "Sign in failed"
                self.after(0, lambda: (
                    self.login_msg.configure(text=msg),
                    self.btn_login.set_text("Sign in"),
                    self.btn_login.set_enabled(True),
                ))

        threading.Thread(target=work, daemon=True).start()

    def _signed_in(self, data):
        """Take the website's answer to a sign-in (self.auth_lock held)."""
        self.token = data["access_token"]
        self.refresh_tok = data.get("refresh_token")
        self.user = data.get("user") or {}
        save_session(self.refresh_tok)

    def _enter(self):
        """Signed in: answer the website's playback and open the workspace."""
        self.relay.start()                    # first: a viewer may be waiting
        st, resp = self._api("GET", "/dvrs")
        self.dvrs = (resp.get("data") or []) if st == 200 else []
        self.after(0, lambda: self._switch(self.screen_main))

    def resume(self):
        """Carry on with the sign-in kept from last time, if there is one, so
        playback works again after a restart with nobody at the PC. Keeps
        trying while the internet is not up yet; signing in by hand wins."""
        if not load_session():
            return
        self.login_msg.configure(text="Signing you in…")

        def say(text):
            if self.login_cv is not None and not self.token:
                self.login_msg.configure(text=text)

        def work():
            try:
                while not self.token:
                    with self.auth_lock:
                        kept = load_session()
                        if self.token or not kept:
                            return
                        st, resp = api("POST", "/refresh", {"refresh_token": kept})
                        data = resp.get("data") or {}
                        if st == 200 and data.get("access_token"):
                            if self.token:    # signed in by hand meanwhile
                                return
                            self._signed_in(data)
                            break
                        if st == 401:         # ended: 14 days unused, or a new password
                            save_session(None)
                    if st == 401:
                        self.after(0, lambda: say("Please sign in again."))
                        return
                    self.after(0, lambda: say("Can't reach the website. Trying again…"))
                    time.sleep(RESUME_RETRY_S)
                else:
                    return
                self._enter()
            except (RuntimeError, tk.TclError):
                pass                          # the window was closed meanwhile

        threading.Thread(target=work, daemon=True).start()

    # =============================================== screen 2 — workspace
    def screen_main(self):
        self._clear()
        self.codec = None
        self.tab = "add"
        self.grid_focus = None
        self.grid_failed = {}
        self.site_sel = ALL_SITES

        # ---------- left: brand, menu, sites, who is signed in ----------
        side = tk.Frame(self, bg=SIDEBAR, width=236, highlightthickness=1,
                        highlightbackground=LINE)
        side.pack(side="left", fill="y", padx=(14, 0), pady=14)
        side.pack_propagate(False)
        self._build_sidebar(side)

        # ---------- right: the page, with the status bar beneath ----------
        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=14, pady=14)

        bar = tk.Frame(main, bg=SIDEBAR, height=32, highlightthickness=1,
                       highlightbackground=LINE)
        bar.pack(side="bottom", fill="x", pady=(12, 0))
        bar.pack_propagate(False)
        self.status_lbl = tk.Label(bar, text="Ready", bg=SIDEBAR, fg=MUTED,
                                   font=F_SM, anchor="w")
        self.status_lbl.pack(side="left", padx=14)
        self.env_lbl = tk.Label(bar, text="", bg=SIDEBAR, fg=MUTED,
                                font=F_SM, anchor="e")
        self.env_lbl.pack(side="right", padx=14)

        self.content = tk.Frame(main, bg=BG)
        self.content.pack(fill="both", expand=True)

        # ---------- the "Add camera" page ----------
        page = tk.Frame(self.content, bg=BG)
        self.page_add = page
        self._page_head(page, "Add a camera", "Everything else is handled for you.")
        body = tk.Frame(page, bg=BG)
        body.pack(fill="both", expand=True)
        # The form keeps its natural width; spare room goes to the preview side.
        body.columnconfigure(0, weight=0, minsize=430)
        body.columnconfigure(1, weight=1, minsize=330)
        body.rowconfigure(0, weight=1)

        self._build_form(body)
        self._build_activity(body)

        # ---------- "Live view" and "Playback" pages, shown when picked ----------
        self.page_prev = self._build_preview_page()
        self.page_pb = self._build_playback_page()
        page.place(x=0, y=0, relwidth=1, relheight=1)

        self._toggle_site()
        self._load_sites()
        root = self._save_root()              # read here: Tk is not for threads
        threading.Thread(target=lambda: (self._check_env(), self.repair_autostart(),
                                         self.upgrade_recorders(root)),
                         daemon=True).start()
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
        self.relay.stop()
        rt, self.refresh_tok = self.refresh_tok, None
        if rt:                                # end the session on the website too
            threading.Thread(target=api, args=("POST", "/logout", {"refresh_token": rt}),
                             daemon=True).start()
        self.token = None
        save_session(None)
        self.user = {}
        self.dvrs = []
        self.added = []
        self.last_dvr_id = None
        self.last_channel = 0
        self.codec = None
        self._switch(self.screen_login)

    def _build_form(self, parent):
        left = tk.Frame(parent, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        c = card(left)
        c.pack(fill="both", expand=True)
        inner = tk.Frame(c, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=18, pady=14)
        inner.columnconfigure(1, weight=1)
        inner.columnconfigure(3, weight=1)

        def lbl(text, r, col=0):
            tk.Label(inner, text=text, bg=PANEL, fg=LABEL, font=F_LBL).grid(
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
                                     values=["dahua", "hikvision", "cpplus", "cpplus_new",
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
        self.in_deliver.set("Via streaming server — no public IP")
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
        tk.Label(head, text="Activity", bg=BG, fg=HEADING, font=F_H2).pack(side="left")
        Btn(head, "Clear", self._clear_log, kind="quiet").pack(side="right")

        logwrap = card(right)
        logwrap.grid(row=3, column=0, sticky="nsew", pady=(8, 14))
        # width=1: fill the column rather than demand Tk's default 80 characters,
        # which squeezed the form and clipped its buttons.
        self.logbox = tk.Text(logwrap, bg=PANEL_2, fg=TEXT, relief="flat",
                              font=F_MONO, state="disabled", wrap="word",
                              padx=12, pady=10, highlightthickness=0, width=1,
                              height=5, selectbackground=PRIMARY,
                              selectforeground="#ffffff")
        sb = ttk.Scrollbar(logwrap, command=self.logbox.yview,
                           style="N.Vertical.TScrollbar")
        self.logbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.logbox.pack(side="left", fill="both", expand=True)
        for tag, col in (("info", TEXT), ("ok", OK), ("warn", WARN),
                         ("bad", BAD), ("dim", MUTED)):
            self.logbox.tag_configure(tag, foreground=col)

        tk.Label(right, text="Added in this session", bg=BG, fg=HEADING,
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
        tk.Label(head, text="Live preview", bg=BG, fg=HEADING, font=F_H2).pack(side="left")
        self.pv_badge = tk.Label(head, text="", bg=BG, fg=MUTED, font=F_LBL)
        self.pv_badge.pack(side="right")

        wrap = card(right)
        wrap.grid(row=1, column=0, sticky="ew", pady=(8, 14))
        # A 16:9 picture area that follows the column's width.
        self.pv_box = tk.Frame(wrap, bg=VIDEO, height=216)
        self.pv_box.pack(fill="x")
        self.pv_box.pack_propagate(False)
        right.bind("<Configure>", self._pv_fit, add="+")
        self.pv_view = VideoView(self.pv_box)
        self.pv_view.place(x=0, y=0, relwidth=1, relheight=1)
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

    # ======================================= sidebar, pages + Live view tab
    NAV = (("add", "Add camera"), ("preview", "Live view"), ("playback", "Playback"))
    NAV_H = 44                        # one item of the menu
    SITE_H, SITE_GAP = 40, 8          # one site in the Sites list, and the gap below

    def _build_sidebar(self, side):
        top = tk.Frame(side, bg=SIDEBAR)
        top.pack(fill="x", padx=16, pady=(20, 0))
        self._brand(top, self.user.get("company") or "")

        # The menu is drawn on a canvas so its highlight can glide between items.
        nav = tk.Canvas(side, height=self.NAV_H * len(self.NAV), bg=SIDEBAR,
                        highlightthickness=0, bd=0, cursor="hand2")
        nav.pack(fill="x", padx=12, pady=(22, 0))
        self.nav = nav
        self.nav_y = self._nav_index(self.tab) * self.NAV_H
        self.nav_hover = None
        nav.bind("<Configure>", lambda _e: self._nav_draw())
        nav.bind("<Motion>", lambda e: self._nav_hover(e.y // self.NAV_H))
        nav.bind("<Leave>", lambda _e: self._nav_hover(None))
        nav.bind("<Button-1>", lambda e: self._nav_click(e.y // self.NAV_H))

        # Packed before the Sites list, so the list gets whatever height is left.
        foot = tk.Frame(side, bg=SIDEBAR)
        foot.pack(side="bottom", fill="x", padx=16, pady=(0, 16))
        tk.Frame(foot, bg=LINE, height=1).pack(fill="x", pady=(0, 12))
        who = tk.Frame(foot, bg=SIDEBAR)
        who.pack(fill="x")
        avatar(who, self.user.get("name")).pack(side="left")
        names = tk.Frame(who, bg=SIDEBAR)
        names.pack(side="left", fill="x", expand=True, padx=(10, 0))
        tk.Label(names, text=elide(self.user.get("name") or "", F_NAME, 150), bg=SIDEBAR,
                 fg=HEADING, font=F_NAME, anchor="w").pack(fill="x")
        tk.Label(names, text=(self.user.get("role") or "").capitalize(), bg=SIDEBAR,
                 fg=MUTED, font=F_SM, anchor="w").pack(fill="x")
        acts = tk.Frame(foot, bg=SIDEBAR)
        acts.pack(fill="x", pady=12)
        Btn(acts, "Open website", lambda: webbrowser.open(SITE_URL),
            kind="ghost", small=True).pack(side="left")
        Btn(acts, "Sign out", self.sign_out, kind="ghost", small=True).pack(side="right")
        self._credit(foot)

        sites = tk.Frame(side, bg=SIDEBAR)
        sites.pack(fill="both", expand=True, padx=12, pady=(22, 12))
        tk.Label(sites, text="SITES", bg=SIDEBAR, fg=FAINT,
                 font=("Segoe UI Semibold", 8)).pack(anchor="w", padx=6, pady=(0, 8))
        cv = tk.Canvas(sites, bg=SIDEBAR, highlightthickness=0, bd=0, cursor="hand2",
                       yscrollincrement=12)
        cv.pack(fill="both", expand=True)
        self.sites_cv = cv
        self.site_hover = None
        cv.bind("<Configure>", lambda _e: self._draw_sites())
        cv.bind("<Motion>", lambda e: self._site_hover(self._site_at(e.y)))
        cv.bind("<Leave>", lambda _e: self._site_hover(None))
        cv.bind("<Button-1>", lambda e: self._site_click(self._site_at(e.y)))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    # ---------- the menu
    def _nav_index(self, key):
        return [k for k, _ in self.NAV].index(key)

    def _nav_draw(self):
        cv = self.nav
        if cv is None:
            return
        try:
            cv.delete("all")
            w = cv.winfo_width()
        except tk.TclError:
            return                            # closed meanwhile
        H = self.NAV_H
        hover = self.nav_hover
        if hover is not None and self.NAV[hover][0] != self.tab:
            round_rect(cv, 0, hover * H + 2, w - 1, hover * H + H - 2, 12,
                       fill="#111c3b", outline="")
        y = self.nav_y
        round_rect(cv, 0, y + 2, w - 1, y + H - 2, 12, fill=ACTIVE, outline=ACTIVE_L)
        cv.create_rectangle(1, y + 13, 4, y + H - 13, fill=ACCENT, outline="")
        for i, (key, text) in enumerate(self.NAV):
            on = key == self.tab
            cv.create_text(18, i * H + H / 2, text=text, anchor="w",
                           fill="#ffffff" if on else (HEADING if i == hover else "#aab7cf"),
                           font=F_NAV_ON if on else F_NAV)

    def _nav_hover(self, i):
        i = i if i is not None and 0 <= i < len(self.NAV) else None
        if i != self.nav_hover:
            self.nav_hover = i
            self._nav_draw()

    def _nav_click(self, i):
        if 0 <= i < len(self.NAV):
            self.show_tab(self.NAV[i][0])

    def _nav_slide(self):
        """Glide the menu's highlight to the tab just chosen."""
        target = self._nav_index(self.tab) * self.NAV_H
        start, t0 = self.nav_y, time.monotonic()
        self.nav_anim += 1
        gen = self.nav_anim

        def step():
            if gen != self.nav_anim:
                return
            p = min(1.0, (time.monotonic() - t0) / ANIM_S)
            self.nav_y = start + (target - start) * (1 - (1 - p) ** 3)
            self._nav_draw()
            if p < 1 and self.nav is not None:
                self.after(ANIM_STEP_MS, step)

        step()

    # ---------- the Sites list
    def _load_sites(self):
        """Count the account's cameras by site, for the Sites list."""
        cv = self.sites_cv

        def work():
            st, resp = self._api("GET", "/live")
            data = resp.get("data") if st == 200 else None
            if not isinstance(data, list):
                return
            cams = [c for c in data if isinstance(c, dict)]
            try:
                self.after(0, lambda: self.sites_cv is cv and self._set_sites(cams))
            except (RuntimeError, tk.TclError):
                pass                          # the window was closed meanwhile

        threading.Thread(target=work, daemon=True).start()

    def _set_sites(self, cams):
        counts = collections.Counter(c.get("location") or UNASSIGNED for c in cams)
        self.sites = sorted(counts.items(), key=lambda kv: kv[0].lower())
        self.sites_total = len(cams)
        if self.site_sel not in counts:
            self.site_sel = ALL_SITES
        self._draw_sites()

    def _site_rows(self):
        return [(ALL_SITES, self.sites_total), *self.sites]

    def _draw_sites(self):
        cv = self.sites_cv
        if cv is None:
            return
        try:
            cv.delete("all")
            w = cv.winfo_width()
        except tk.TclError:
            return
        y = 0
        for i, (name, n) in enumerate(self._site_rows()):
            on = self.tab == "preview" and name == self.site_sel
            hover = i == self.site_hover and not on
            round_rect(cv, 1, y + 1, w - 2, y + self.SITE_H, 10,
                       fill=ACTIVE if on else ("#14203f" if hover else "#0f1834"),
                       outline=ACTIVE_L if on else (LINE_2 if hover else LINE))
            font = F_SITE_ON if on else F_SITE
            mid = y + self.SITE_H / 2 + 1
            cv.create_text(14, mid, text=elide(name, font, w - 70), anchor="w",
                           fill="#ffffff" if on else TEXT, font=font)
            cv.create_text(w - 14, mid, text=str(n), anchor="e", fill=COUNT, font=F_SITE_ON)
            y += self.SITE_H + self.SITE_GAP
        cv.configure(scrollregion=(0, 0, w, max(1, y - self.SITE_GAP)))

    def _site_at(self, y):
        y = self.sites_cv.canvasy(y)
        i = int(y // (self.SITE_H + self.SITE_GAP))
        inside = y - i * (self.SITE_H + self.SITE_GAP) <= self.SITE_H
        return i if inside and 0 <= i < len(self._site_rows()) else None

    def _site_hover(self, i):
        if i != self.site_hover:
            self.site_hover = i
            self._draw_sites()

    def _site_click(self, i):
        """Show the site's cameras on the Live view tab, as the website does."""
        if i is None:
            return
        self.site_sel = self._site_rows()[i][0]
        if self.tab != "preview":
            self.show_tab("preview")
        else:
            self._grid_pick_site()

    # ---------- pages
    def _page_head(self, page, title, sub=""):
        """The title bar at the top of a page: title and summary on the left,
        the page's buttons on the right. Returns (title, summary, buttons,
        the row the title is in)."""
        head = tk.Frame(page, bg=SIDEBAR, highlightthickness=1, highlightbackground=LINE)
        head.pack(fill="x", pady=(0, 14))
        inner = tk.Frame(head, bg=SIDEBAR)
        inner.pack(fill="x", padx=(22, 14), pady=12)
        actions = tk.Frame(inner, bg=SIDEBAR)
        actions.pack(side="right")
        words = tk.Frame(inner, bg=SIDEBAR)
        words.pack(side="left", fill="x", expand=True)
        row = tk.Frame(words, bg=SIDEBAR)
        row.pack(fill="x")
        t = tk.Label(row, text=title, bg=SIDEBAR, fg=HEADING, font=F_H1, anchor="w")
        t.pack(side="left")
        s = tk.Label(words, text=sub, bg=SIDEBAR, fg=MUTED, font=F_SM,
                     anchor="w", justify="left")
        s.pack(fill="x")
        return t, s, actions, row

    def _slide_in(self, page, dx=26):
        """Show a page, easing it in from a little to the right."""
        self.page_anim += 1
        gen, t0 = self.page_anim, time.monotonic()
        page.place(x=dx, y=0, relwidth=1, relheight=1)

        def step():
            if gen != self.page_anim:
                return
            p = min(1.0, (time.monotonic() - t0) / ANIM_S)
            try:
                page.place_configure(x=round(dx * (1 - p) ** 3))
            except tk.TclError:
                return                        # closed meanwhile
            if p < 1:
                self.after(ANIM_STEP_MS, step)

        step()

    def show_tab(self, key):
        if key == self.tab:
            return
        old, self.tab = self.tab, key
        self._nav_slide()
        self._draw_sites()
        # Nothing plays while it can't be seen.
        if old == "add":
            self.stop_preview()
        elif old == "preview":
            self._grid_stop()
        elif old == "playback":
            self.pb_stop()
        pages = {"add": self.page_add, "preview": self.page_prev, "playback": self.page_pb}
        pages[old].place_forget()
        self._slide_in(pages[key])
        if key == "preview":
            self.grid_focus = None
            self._grid_title()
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
                           "location": c.get("location") or "", "id": c.get("id")}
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
        page = tk.Frame(self.content, bg=BG)
        # Titled with the site picked in the Sites list.
        self.grid_title, self.grid_sub, bar, row = self._page_head(page, ALL_SITES)
        self.grid_count = tk.Label(row, text="", bg=SIDEBAR, fg=MUTED, font=F_SM)
        self.grid_count.pack(side="left", padx=(14, 0), pady=(6, 0))

        # Left to right: back and page arrows (each shown only when needed),
        # cameras per page, refresh.
        self.grid_back = Btn(bar, "◀  All cameras", self._grid_all, kind="ghost", small=True)
        # Beside "All cameras" while one camera is enlarged.
        self.grid_ip = Btn(bar, "Change IP",
                           lambda: self.grid_focus and self.change_camera_ip(self.grid_focus),
                           kind="ghost", small=True)
        self.grid_remove = Btn(bar, "Remove camera",
                               lambda: self.grid_focus and self.remove_camera(self.grid_focus),
                               kind="danger", small=True)
        self.grid_nav = tk.Frame(bar, bg=SIDEBAR)
        Btn(self.grid_nav, "‹", lambda: self._grid_turn(-1), small=True).pack(side="left")
        self.grid_pages = tk.Label(self.grid_nav, text="", bg=SIDEBAR, fg=TEXT,
                                   font=F_SM, padx=8)
        self.grid_pages.pack(side="left")
        Btn(self.grid_nav, "›", lambda: self._grid_turn(1), small=True).pack(side="left")

        self.grid_sizes = tk.Frame(bar, bg=SIDEBAR)
        self.grid_sizes.pack(side="left")
        self.grid_size_btns = {}
        for n in GRID_SIZES:
            k = round(n ** .5)
            b = Btn(self.grid_sizes, f"{k} × {k}", lambda n=n: self._grid_pick_size(n),
                    small=True)
            b.pack(side="left", padx=(0, 6))
            self.grid_size_btns[n] = b
        self._grid_style_sizes()
        Btn(bar, "Refresh", self._grid_retry_all, kind="ghost", small=True).pack(
            side="left", padx=(6, 0))

        self.grid_area = tk.Frame(page, bg=BG)
        self.grid_area.pack(fill="both", expand=True)
        self.grid_area.bind("<Configure>", self._grid_resized)
        return page

    def _grid_title(self):
        self.grid_title.configure(text=self.site_sel)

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
        self.grid_remove.pack_forget()
        self.grid_ip.pack_forget()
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
            self._set_sites(cams)
            self._grid_title()
            how = ("Double-click one to enlarge it." if self._is_viewer() else
                   "Double-click one to enlarge it, right-click it to change its IP or remove it.")
            self.grid_sub.configure(text=f"{note}  {how}")
            self.update_idletasks()
            self._grid_layout()

        self.load_live_cameras(done)

    def _grid_need_ffmpeg(self):
        """Live view plays video with ffmpeg: offer to install it."""
        self.grid_sub.configure(text="Live view plays video with ffmpeg, "
                                     "which isn't on this PC yet.")
        msg = tk.Frame(self.grid_area, bg=BG)
        msg.place(relx=.5, rely=.4, anchor="center")
        tk.Label(msg, text="ffmpeg is needed to show video", bg=BG, fg=HEADING,
                 font=F_H2).pack()
        tk.Label(msg, text="It's free and installs in a minute or two.",
                 bg=BG, fg=MUTED, font=F_SM).pack(pady=(4, 14))

        def install():
            if self.busy:
                return
            self._lock(True)
            btn.set_enabled(False)
            btn.set_text("Installing ffmpeg…")
            self.status("Installing ffmpeg…", ACCENT)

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
        site = self.site_sel
        if site == ALL_SITES:
            return self.grid_cams
        return [c for c in self.grid_cams if (c["location"] or UNASSIGNED) == site]

    def _grid_pick_site(self):
        self.grid_page = 0
        self.grid_focus = None
        self._grid_title()
        self._draw_sites()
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
            b.set_kind("on" if n == self.grid_per_page else "ghost")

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
            self.grid_back.pack(side="left", padx=(0, 10), before=self.grid_sizes)
            if not self._is_viewer():
                if (self.grid_focus.get("url") or "").lower().startswith("rtsp://"):
                    self.grid_ip.pack(side="left", padx=(0, 10), before=self.grid_sizes)
                self.grid_remove.pack(side="left", padx=(0, 10), before=self.grid_sizes)
        else:
            self.grid_back.pack_forget()
            self.grid_remove.pack_forget()
            self.grid_ip.pack_forget()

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
            self.grid_nav.pack(side="left", padx=(0, 12), before=self.grid_sizes)
        else:
            self.grid_nav.pack_forget()

        if not shown:
            self.grid_count.configure(text="")
            msg = tk.Frame(area, bg=BG)
            msg.place(relx=.5, rely=.4, anchor="center")
            tk.Label(msg, text="No cameras yet", bg=BG, fg=HEADING, font=F_H2).pack()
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
        mixed = self.site_sel == ALL_SITES
        for i, cam in enumerate(shown):
            t = PreviewTile(inner, self, cam, vw, vh, fps, prefer_sub, self._grid_open,
                            subtitle=cam.get("location", "") if mixed else "")
            t.view.bind("<Button-3>", lambda e, cam=cam: self._grid_menu(e, cam))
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

    # ------------------------------------------------ removing a camera
    def _grid_menu(self, e, cam):
        """Right-click a camera: offer to change its address or remove it."""
        if self._is_viewer() or self.busy:
            return
        m = tk.Menu(self, tearoff=0, bg=PANEL, fg=TEXT, activebackground=PRIMARY,
                    activeforeground="#ffffff", relief="flat", bd=0, font=F_SM)
        if (cam.get("url") or "").lower().startswith("rtsp://"):     # set up on this PC
            m.add_command(label="Change IP address…",
                          command=lambda: self.change_camera_ip(cam))
        m.add_command(label=f"Remove “{cam['name']}”…",
                      command=lambda: self.remove_camera(cam))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def address_changed(self):
        """A camera has a new address: show it from there. Any thread."""
        def refresh():
            if self.login_cv is not None:
                return
            if self.tab == "preview":
                self._grid_refresh()
            elif self.tab == "playback":
                self._pb_load_cams()
        try:
            self.after(0, refresh)
        except (RuntimeError, tk.TclError):
            pass                              # the window was closed meanwhile

    def change_camera_ip(self, cam):
        """Ask for a camera's new IP address, check it, and use it here and on
        the website. Login, channel, name and recordings stay the same."""
        if self.busy:
            return
        name, old = cam.get("name") or "this camera", url_address(cam["url"])
        if not is_admin():
            messagebox.showwarning(
                "Administrator needed",
                "Changing a camera's address needs administrator rights.\n\n"
                "Close NorisVue, right-click it and choose “Run as administrator”.")
            return
        text = simpledialog.askstring(
            "Change IP address", f"New IP address for “{name}”:", initialvalue=old, parent=self)
        if text is None or text.strip() == old:
            return
        new = clean_address(text)
        if not new:
            messagebox.showerror("Change IP address",
                                 f"“{text.strip()}” is not an IP address.\n\n"
                                 "It should look like 192.168.0.12.")
            return
        root, stream = self._save_root(), cam["stream"]
        self._lock(True)
        self.status(f"Checking {new}…", ACCENT)

        def after(fn):
            try:
                self.after(0, fn)
            except (RuntimeError, tk.TclError):
                pass                          # the window was closed meanwhile

        def check():
            ff = self.ffmpeg or find_ffmpeg()
            why = camera_answers(ff, with_address(cam["url"], new)) if ff else None
            after(lambda: checked(why))

        def checked(why):
            if why and not messagebox.askyesno(
                    "Change IP address",
                    f"At {new}, {why}.\n\nUse this address anyway?",
                    icon="warning", default="no"):
                self._lock(False)
                self.status("Address not changed", MUTED)
                return
            self.status(f"Moving {name} to {new}…", ACCENT)
            threading.Thread(target=move, daemon=True).start()

        def move():
            problem = site = None
            try:
                with self.addr_lock:
                    change_address(root, stream, new)
                self.log(f"✔ {name} moved from {old} to {new}", "ok")
                st, resp = self._api("GET", "/cameras")
                row = next((c for c in resp.get("data") or []
                            if c.get("stream_name") == stream), None) if st == 200 else None
                if row:
                    keep = ("name", "channel_no", "stream_type", "stream_name",
                            "location", "enabled")
                    st, resp = self._api("PUT", f"/cameras/{row['id']}",
                                         {**{k: row.get(k) for k in keep}, "camera_ip": new})
                if st != 200:
                    site = website_problem(st, resp)[0]
                    self.log(f"… The website still shows {old}: {site}", "warn")
            except Exception as e:
                problem = str(e)
                self.log(f"✖ {name}: address not changed: {e}", "bad")
            after(lambda: finish(problem, site))

        def finish(problem, site):
            self._lock(False)
            if problem:
                self.status("Address not changed", BAD)
                messagebox.showerror("Change IP address",
                                     f"The address could not be changed.\n\n{problem}")
                return
            self.status(f"{name} is now at {new}", OK)
            self.address_changed()
            if site:
                messagebox.showwarning(
                    "Change IP address",
                    f"{name} now uses {new} on this PC, but the website still shows "
                    f"{old}.\n\n{site}")

        threading.Thread(target=check, daemon=True).start()

    def remove_camera(self, cam):
        """Take a camera off the account and, when it is set up on this PC,
        undo that too, so it isn't sent anywhere and doesn't come back at the
        next power-on. Its recordings on this PC are deleted only if asked.
        The account goes first: if the website refuses, nothing is changed."""
        if self.busy:
            return
        name = cam.get("name") or "this camera"
        if (self.user.get("role") or "").lower() != "owner":
            messagebox.showinfo(
                "Owner needed",
                "Only your company's Owner can remove a camera.\n\n"
                "Sign in as the Owner, or ask them to remove it.")
            return
        if not cam.get("id"):
            messagebox.showwarning(
                "Website not reachable",
                "NorisVue can't reach the website right now, so it can't remove "
                "cameras.\n\nCheck this PC's internet connection, press “Refresh”, "
                "then try again.")
            return
        root = self._save_root()
        stream = cam.get("stream") or ""
        if not re.fullmatch(r"[A-Za-z0-9_-]+", stream):
            stream = ""                       # not a name this app gave: touch nothing here
        here = bool(stream) and os.path.isfile(os.path.join(root, f"start_{stream}.bat"))
        recorder = bool(stream) and (os.path.isfile(rec_script(root, stream))
                                     or os.path.isdir(rec_folder(root, stream)))
        if (here or recorder) and not is_admin():
            messagebox.showwarning(
                "Administrator needed",
                "Removing a camera set up on this PC needs administrator rights.\n\n"
                "Close NorisVue, right-click it and choose “Run as administrator”.")
            return

        what = "It comes off your account, so it no longer shows here or on the website."
        if here:
            what += ("\nThis PC stops sending it, and it won't start again when "
                     "the PC is switched on.")
        elif cam.get("kind") == "hls":
            what += ("\n\nIt is set up on another PC. To stop that PC sending it "
                     "too, remove it in NorisVue on that PC instead.")
        if not messagebox.askyesno(
                "Remove camera",
                f"Remove “{name}”?\n\n{what}\n\nThis can't be undone. To have it "
                "back, add it again on the “Add camera” tab.",
                icon="warning", default="no"):
            return
        wipe = False
        if recorder:
            info = recording_summary(rec_folder(root, stream))
            if info["count"]:
                wipe = messagebox.askyesnocancel(
                    "Remove camera",
                    f"Also delete the {fmt_size(info['bytes'])} of {name} "
                    "recorded on this PC?\n\nYes deletes them, No keeps them.")
                if wipe is None:
                    return
            self.pb_stop()                    # it may be playing one of those files

        self._lock(True)
        self.status(f"Removing {name}…", ACCENT)
        self.log("", "dim")
        self.log(f"──── Removing {name} ────", "dim")

        def work():
            st, resp = self._api("DELETE", f"/cameras/{cam['id']}")
            if st not in (200, 204, 404):     # 404: already gone, e.g. on the website
                problem = website_problem(st, resp)
                self.log(f"✖ Not removed from your account: {problem[0]}", "bad")
                self.log("  Nothing was changed.", "dim")
                return finish(problem)
            self.log("✔ Removed from your account", "ok")
            if here:
                self.remove_stream_here(root, stream)
            if recorder:
                self.stop_recording(root, stream, wipe)
            self.log("──── Done ────", "ok")
            finish(None)

        def finish(problem):
            try:
                self.after(0, lambda: done(problem))
            except (RuntimeError, tk.TclError):
                pass                          # the window was closed meanwhile

        def done(problem):
            self._lock(False)
            if problem:
                self.status("Camera not removed", BAD)
                messagebox.showerror("Camera not removed",
                                     f"Could not remove “{name}”.\n\n"
                                     f"{problem[0]}\n\n{problem[1]}")
                return
            self.status(f"{name} removed", OK)
            if stream:
                self.added = [a for a in self.added if f"/{stream}/" not in a.get("url", "")]
                self._render_added()
            self.grid_failed.pop(cam.get("url"), None)
            if self.grid_focus == cam:
                self.grid_focus = None
            if self.tab == "preview":
                self._grid_refresh()

        threading.Thread(target=work, daemon=True).start()

    def remove_stream_here(self, root, stream):
        """Undo what setting up `stream` did on this PC: stop sending it, stop
        it starting at power-on, and delete its scripts, folder and log. Its
        recorder is apart: see stop_recording. Runs in a worker thread."""
        run(["schtasks", "/end", "/tn", f"NORIS_{stream}"], timeout=30)
        self.disable_autostart(stream)
        stop_streamer(stream)
        for path in (os.path.join(root, f"start_{stream}.bat"),
                     os.path.join(root, f"start_{stream}.vbs"),
                     os.path.join(root, "logs", f"{stream}.log")):
            try:
                os.remove(path)
            except OSError:
                pass
        if stream.lower() not in (REC_DIR, "logs"):
            shutil.rmtree(os.path.join(root, stream), ignore_errors=True)
        self.log("✔ Stopped on this PC; it won't start again at power-on", "ok")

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
        page = tk.Frame(self.content, bg=BG)
        self._page_head(page, "Playback",
                        "Plays the recordings saved on this PC, or straight from the "
                        "recorder's own disk. Neither affects the live stream.\nFrom the "
                        "recorder, check the time printed on the picture: one with no "
                        "footage for that moment may show live video instead.")

        # ---- what to play
        pick = card(page)
        pick.pack(fill="x")
        row = tk.Frame(pick, bg=PANEL)
        row.pack(fill="x", padx=14, pady=10)

        def lbl(text):
            tk.Label(row, text=text, bg=PANEL, fg=LABEL, font=F_LBL).pack(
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
        tk.Label(rec, text="RECORD ON THIS PC", bg=PANEL, fg=LABEL, font=F_LBL).pack(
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
        self.pb_pos = tk.Label(ctl, text="", bg=BG, fg=HEADING,
                               font=("Segoe UI Semibold", 11))
        self.pb_pos.pack(side="right", padx=14)

        # TIMELINE: your team's timeline goes in here. Empty, it takes no room.
        self.pb_timeline_slot = tk.Frame(page, bg=BG)
        self.pb_timeline_slot.pack(side="bottom", fill="x")

        # ---- the picture
        vid = card(page)
        vid.pack(fill="both", expand=True, pady=(12, 0))
        bar = tk.Frame(vid, bg=PANEL, height=32)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        self.pb_badge = tk.Label(bar, text="", bg=PANEL, fg=MUTED, font=F_LBL)
        self.pb_badge.pack(side="right", padx=8)
        self.pb_title = tk.Label(bar, text="", bg=PANEL, fg=HEADING,
                                 font=("Segoe UI Semibold", 9), anchor="w")
        self.pb_title.pack(side="left", padx=(8, 4))
        self.pb_box = tk.Frame(vid, bg=VIDEO)
        self.pb_box.pack(fill="both", expand=True)
        self.pb_view = VideoView(self.pb_box, font=F_BODY)
        self.pb_view.place(x=0, y=0, relwidth=1, relheight=1)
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
        self._pb_badge("LOADING…", ACCENT)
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
                "Close NorisVue, right-click it and choose “Run as administrator”.")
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
        self.pb_rec_info.configure(text="Saving…", fg=ACCENT)
        self.status("Changing recording…", ACCENT)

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
                self.pb_view.show_image(self.pb_img)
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
        self.pb_view.show_text(text)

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
        self.status("Installing FFmpeg & IIS…", ACCENT)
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
        self.status("Scanning…", ACCENT)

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
                    "title NorisVue - Stop all cameras\r\n"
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

        for old in (f"NORIS CCTV {IIS_PORT}", f"Live Walla {IIS_PORT}",
                    f"NorisVue {IIS_PORT}"):
            run(["netsh", "advfirewall", "firewall", "delete", "rule",
                 f"name={old}"], timeout=30)
        run(["netsh", "advfirewall", "firewall", "add", "rule",
             f"name=NorisVue {IIS_PORT}", "dir=in", "action=allow",
             "protocol=TCP", f"localport={IIS_PORT}"], timeout=30)
        self.log("✔ Firewall opened", "ok")
        return True

    def enable_autostart(self, stream_name, bat):
        """Bring the camera back by itself, with no window: at every power-on,
        before anyone signs in, from a boot task run as SYSTEM, which has no
        desktop to show a window on. That needs administrator rights; without
        them, at sign-in, from a hidden launcher in the Startup folder."""
        task = f"NORIS_{stream_name}"
        startup = startup_folder()
        stubs = [os.path.join(startup, f"{stream_name}{ext}") for ext in (".bat", ".vbs")]

        def drop_stubs():
            for stub in stubs:
                try:
                    os.remove(stub)
                except OSError:
                    pass

        if is_admin():
            run(["schtasks", "/delete", "/tn", task, "/f"], timeout=30)
            ok = register_boot_task(task, bat)
            if not ok:        # the short form: at boot, with Windows' defaults
                rc, _ = run(["schtasks", "/create", "/tn", task, "/tr", f'"{bat}"',
                             "/sc", "onstart", "/rl", "highest", "/ru", "SYSTEM", "/f"],
                            timeout=60)
                ok = rc == 0
            if ok:
                drop_stubs()              # or it would start a second copy at sign-in
                self.log("✔ Starts automatically at every power-on, hidden", "ok")
                self.ensure_real_boot()
                return True
            self.log("… Boot task refused; using sign-in startup instead", "warn")

        run(["schtasks", "/delete", "/tn", task, "/f"], timeout=30)
        drop_stubs()
        try:
            os.makedirs(startup, exist_ok=True)
            with open(stubs[1], "w", newline="", errors="replace") as fh:
                fh.write(hidden_launcher(bat))
            self.log("✔ Starts automatically when you sign in, hidden", "ok")
            self.log("… To start at power-on, before anyone signs in, "
                     "open NorisVue as administrator once", "warn")
            return True
        except Exception as e:
            self.log(f"… Could not set automatic start: {e}", "warn")
            return False

    def ensure_real_boot(self):
        """Boot tasks only start when Windows really starts. With Fast Startup
        on, switching the PC on resumes it instead, and the cameras stay off,
        so turn it off. Needs administrator rights."""
        if not fast_startup_on():
            return
        if turn_off_fast_startup():
            self.log("✔ Windows Fast Startup turned off, so cameras start "
                     "every time the PC is switched on", "ok")
        else:
            self.log("… Windows Fast Startup is on: cameras start after a Restart, "
                     "but not after Shut down. Turn it off in Power Options.", "warn")

    def repair_autostart(self):
        """Make every camera on this PC start at every power-on, with no
        window. Cameras set up by an older NorisVue have boot tasks with
        Windows' defaults (see "start at power-on"): rewrite them. Cameras set
        up while it ran without administrator rights start only at sign-in,
        from the Startup folder: give them a boot task in its place. Also make
        sure switching the PC on really boots it. Cameras running carry on.
        Needs administrator rights."""
        if not is_admin():
            return
        rc, out = run(["schtasks", "/query", "/fo", "csv", "/nh"], timeout=120)
        tasks = sorted(set(re.findall(r'^"\\(NORIS_[^"\\]+)"', out, re.M)))
        stubs = login_stubs()
        if not tasks and not stubs:
            return                            # no camera starts on this PC
        fixed = 0
        for task in tasks:
            rc, desc = run(["schtasks", "/query", "/tn", task, "/xml"], timeout=30)
            if rc != 0 or BOOT_TASK_MARK in desc:
                continue
            bat = boot_task_bat(desc)
            if os.path.isfile(bat) and register_boot_task(task, bat):
                fixed += 1
        for name, stub, bat in stubs:
            if register_boot_task(f"NORIS_{name}", bat):
                try:
                    os.remove(stub)           # the boot task starts it now
                except OSError:
                    pass
                fixed += 1
        if fixed:
            self.log(f"✔ {fixed} camera script{'' if fixed == 1 else 's'} "
                     "set to start at every power-on", "ok")
        self.ensure_real_boot()

    def disable_autostart(self, name):
        """Undo enable_autostart(name, …)."""
        run(["schtasks", "/delete", "/tn", f"NORIS_{name}", "/f"], timeout=30)
        for ext in (".bat", ".vbs"):
            try:
                os.remove(os.path.join(startup_folder(), f"{name}{ext}"))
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
                    '<!-- Written by NorisVue. Recordings stay on this PC: '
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
                fh.write("' NorisVue - records the camera quietly\r\n")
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

    def upgrade_recorders(self, root):
        """Rewrite the recorders an older NorisVue wrote in `root`, keeping
        each camera's address and days, so every camera keeps exactly its days
        and lists its recordings in index.csv. Each such recorder restarts
        once, for a few seconds; what it recorded stays, and the live stream
        is not touched. Needs administrator rights: they run as SYSTEM."""
        if not is_admin():
            return
        try:
            names = sorted(os.listdir(root))
        except OSError:
            return
        for fn in names:
            m = re.fullmatch(r"record_(.+)\.bat", fn, re.I)
            if not m:
                continue
            try:
                with open(os.path.join(root, fn), errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            if REC_SCRIPT_MARK in text:
                continue                      # already up to date
            days = re.search(r'^set "KEEP_DAYS=(\d+)"', text, re.M)
            url = re.search(r'-i\s+"(rtsp://[^"]+)"', text)
            if not days or not int(days.group(1)) or not url:
                continue                      # not one of ours, or not recording
            title = re.search(r"^title\s+NORIS REC\s+-\s+(.+?)\s*$", text, re.M)
            stream = m.group(1)
            name = title.group(1) if title else stream
            self.log(f"Updating how {name} keeps its recordings…", "dim")
            self.start_recording(root, stream, name,
                                 url.group(1).replace("%%", "%"),   # undo .bat escaping
                                 int(days.group(1)))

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
        self.status("Testing the camera…", ACCENT)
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
        self._pv_badge("RECONNECTING…" if reconnect else "CONNECTING…", WARN if reconnect else ACCENT)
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
        self.pv_view.show_image(self.pv_img)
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
        self.pv_view.show_text(text)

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
        self.after(0, lambda: self.status("Working…", ACCENT))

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
                                 "Try a different channel number. A newer CP Plus "
                                 "camera needs brand cpplus_new.")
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
                pub, port, scheme = f"{PUSH_HOST}:8080", PUSH_HLS, "https"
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
            want = ((f"{PUSH_HOST}:8080", PUSH_HLS, "https") if mode == "push"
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
                fh.write("' NorisVue - runs the camera quietly\r\n")
                fh.write(f'CreateObject("WScript.Shell").Run """{bat}""", 0, False\r\n')
        except Exception:
            vbs = None

        self.write_stop_script(root)
        self.enable_autostart(stream_name, bat)

        try:
            if vbs:
                subprocess.Popen(["wscript.exe", vbs], creationflags=NO_WINDOW)
            else:             # still hidden: a console of its own, never shown
                subprocess.Popen(["cmd", "/c", bat], creationflags=NO_WINDOW)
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
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    mutex, already_open = hold_app_mutex()
    home = install_folder()
    if home and not already_open and apply_update(home, build_number()):
        sys.exit(0)
    app = SetupApp()
    app.resume()
    try:
        app.mainloop()
    finally:
        app.stop_all_video()
