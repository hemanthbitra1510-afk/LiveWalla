# Troubleshooting

Work through this in order. Nearly every problem is one of three things:
video isn't being produced, isn't being served, or the website holds the wrong
address.

---

## Start here

On the site PC:

```
tasklist | findstr ffmpeg
```

**Nothing listed** — no video is being produced. Go to *Nothing is streaming*.

**One process per camera** — good. Go to *Video is streaming but not visible*.

**Two or more per camera** — that is itself the problem. Go to *Duplicate
processes*.

Then read the log, which answers most questions outright:

```
type D:\LiveStreaming\logs\<camera>.log
```

| Last lines show | Meaning |
|---|---|
| `frame=` climbing | Working. The fault is downstream. |
| `401 Unauthorized` | Wrong camera password |
| `404 Not Found` | Wrong channel number |
| `Connection timed out` | Wrong IP, or camera is off |
| `Failed to open file index0.ts` | The folder does not exist |
| `ffmpeg is not recognized` | ffmpeg not installed on this PC |
| `speed=` below `1.0x` | The PC cannot keep up |

---

## Nothing is streaming

### ffmpeg is not installed

```
ffmpeg -version
```

If that fails, install it. Where `winget` exists:

```
winget install Gyan.FFmpeg
```

Where it does not — PowerShell as Administrator:

```powershell
$zip = "$env:TEMP\ffmpeg.zip"
Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $zip
Expand-Archive $zip "$env:TEMP\ffmpeg-x" -Force
$src = (Get-ChildItem "$env:TEMP\ffmpeg-x" -Directory)[0].FullName
Remove-Item C:\ffmpeg -Recurse -Force -ErrorAction SilentlyContinue
Move-Item $src C:\ffmpeg
$p = [Environment]::GetEnvironmentVariable("Path","Machine")
if ($p -notlike "*C:\ffmpeg\bin*") {
  [Environment]::SetEnvironmentVariable("Path", "$p;C:\ffmpeg\bin", "Machine")
}
```

Close and reopen the terminal afterwards.

Note the `essentials` build lacks libx265. An H.265 camera needs the `full`
build.

### The script was never started

```
D:\LiveStreaming\start_<camera>.bat
```

Run it directly rather than through the hidden launcher, so you can read the
output.

### Cameras stay off after the PC is switched on

Each camera starts at boot from a scheduled task (`NORIS_<camera>`, and
`NORIS_REC_<camera>` for its recorder) that runs as SYSTEM, before anyone
signs in. Open NorisVue once with **Run as administrator**: it brings
these tasks up to date and turns off Windows **Fast Startup**. While Fast
Startup is on, **Shut down** hibernates the PC instead, so switching it on
starts nothing until the next **Restart**.

Tasks made by older versions also kept Windows' defaults: no start while
the PC is on battery (a laptop, or a UPS connected by USB) and a stop after
3 days. Updated tasks have neither. Check them with:

```
schtasks /query /tn NORIS_<camera> /v /fo list
```

### Wrong password

Passwords are case-sensitive. `Admin.123$` and `admin.123$` are different
cameras' passwords in a typical install.

If the password contains `$`, `@`, `#` or `%`, it is percent-encoded in the URL
— and **inside a .bat file every `%` must be doubled**:

```
Admin.123$   →   Admin.123%24   →   in a .bat:  Admin.123%%24
```

Written singly, `%24` is read as parameter 2 followed by `4`, and the password
silently becomes `Admin.1234`. The setup tool handles this; hand-edited files
must do it manually.

---

## Duplicate processes

Two copies of ffmpeg for one camera will:

- fight over the log file — *"The process cannot access the file"*
- in push mode, both claim the same path and the server ends up serving nothing

### Find what is registering them

```
schtasks /query /fo table | findstr NORIS
dir "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
```

Appearing in **both** is the cause: one starts at boot, another at login.

### Fix

```
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\<camera>.bat"
taskkill /F /IM ffmpeg.exe
```

Then start one and confirm it stays single. To set every camera consistently,
run as administrator:

```
D:\LiveStreaming\setup_autostart.bat
```

It removes one method when it registers the other.

Also look for leftovers from earlier testing — a stale `test_cam1.bat` in
Startup will keep running a camera you thought you had removed.

---

## Video is streaming but not visible

### Check the address the website is using

Live View → F12 → Network → reload → click the `live` request → Preview.

Find your camera and look at `hls_url`:

**`null`** — the site has no address. Recorders → edit that site → set Public
IP, HTTP port and Scheme.

**Camera missing entirely** — it is disabled. Cameras → edit → tick *Show this
camera in Live View*.

**An address that differs from the working one** — that is the fault. Compare
against a camera that works.

### Local mode: IIS problems

| Symptom | Cause | Fix |
|---|---|---|
| `404.3` | IIS does not know `.m3u8` | Add MIME types, or place `web.config` in the streaming folder |
| `404` with a correct path | IIS points at the wrong folder | Physical path must be the **parent**, e.g. `D:\LiveStreaming`, not a camera folder |
| Works on the PC, not elsewhere | Firewall | `netsh advfirewall firewall add rule name="NORIS CCTV 8080" dir=in action=allow protocol=TCP localport=8080` |
| Site does not exist | IIS never configured | Run `setup_iis.bat` as administrator |

MIME types by hand:

```
%SystemRoot%\system32\inetsrv\appcmd set config /section:staticContent /+[fileExtension='.m3u8',mimeType='application/vnd.apple.mpegurl']
%SystemRoot%\system32\inetsrv\appcmd set config /section:staticContent /+[fileExtension='.ts',mimeType='video/mp2t']
```

### Push mode: no stream on that path

```
{"status":"error","error":"no stream is available on path 'name'"}
```

The server has no publisher on that path. In order of likelihood:

1. **ffmpeg is not running** — `tasklist | findstr ffmpeg`
2. **Duplicates** — two publishers on one path, see above
3. **It never arrives** — test the route out:
   ```
   curl -v telnet://stream.norisvue.com:1935
   ```
   Connecting means the network path is fine and the fault is in the handshake
   or on the server.
4. **Server side** — on the server itself, not the site PC:
   ```
   ss -lntp | grep -E ':1935|:8888'
   curl -s http://127.0.0.1:9997/v3/paths/list
   ```

### Mixed content

An `https://` website cannot load `http://` video. The browser blocks it
silently apart from a console warning.

Either give the site a certificate and set its scheme to `https`, or deliver
through a server that already has HTTPS.

### Cross-origin blocked

The player fetches the playlist with JavaScript, so the server must permit it.
Place `web.config` in the streaming folder — it sets the required headers, the
MIME types, and disables caching in one file.

---

## Playback problems

### Repeated 404s on `.ts` files

The player is requesting segments that have already been deleted — it has
fallen too far behind. A cached playlist is the usual cause.

Confirm `web.config` is present in the streaming folder; it disables caching.
Then hard-refresh with `Ctrl+Shift+R`.

The player rejoins the live edge after three missing segments, and scripts
keep ten segments rather than six, which together prevent this recurring.

### Stutters every second or two

Keyframes not aligned to segments. Ensure the script uses:

```
-c:v libx264 -preset veryfast -tune zerolatency -bf 0 -g 50 -keyint_min 50 -sc_threshold 0
```

Not `-c:v copy`, which only looks smooth by luck.

### Jerky, low frame rate

Check `speed=` in the log.

**Below `1.0x`** — the PC cannot keep up. Set that camera to **Sub** quality, or
lower the resolution further in its script.

**At `1.0x` but fps well below the camera's rate** — frames are being lost
before ffmpeg sees them. Usually too many simultaneous connections to the
camera: the recorder's own display, monitoring software and ffmpeg all
competing. Close what you can, or use the sub stream.

### Long delay

The player keeps roughly six seconds of cushion so that a late segment does
not cause a visible hitch. To reduce it, lower `maxBufferLength` in
`VideoPlayer.jsx` and rebuild — accepting more stutter in exchange.

---

## Recording on the site PC

Recording and the live stream are separate programs, so a recording problem
never stops the live picture, and the reverse.

### Playback says "Nothing has been recorded on this PC"

The camera is not recorded, or was set up on a different PC. On the Playback
tab, set **Record on this PC** to the days wanted and press **Save** (run NorisVue
as administrator). Within a minute the row should show **● Recording**.

### "Not recording right now"

The recorder is running but no new video has arrived. Read
`D:\LiveStreaming\logs\<camera>_rec.log`:

| In the log | Meaning |
|---|---|
| `401 Unauthorized` | The camera's password changed. Remove and re-add the camera |
| `Connection refused`, `timed out` | Camera off or unreachable; the recorder retries every 5 s by itself |
| `453`, or the camera keeps dropping the connection | Too many connections to the camera. Use Sub, or record fewer cameras |

### Disk filling up

Lower the days kept on the Playback tab: older files are deleted within ten
minutes. Whatever the setting, the recorder keeps 5 GB free by deleting the
oldest recordings of any camera first, as a DVR overwrites.

---

## Website problems

| Symptom | Cause |
|---|---|
| Signed out unexpectedly | Access tokens last 15 minutes and renew silently. Persisting means a clock or refresh-token problem. |
| `Route not found` | Backend files not uploaded, or `.htaccess` missing |
| `500` on any call | Check `config.php` database credentials |
| Camera will not save — name in use | Camera names must be unique within a company |
| Camera will not save — address in use | Camera IPs must be unique within a company |

---

## Setup tool problems

| Symptom | Cause |
|---|---|
| "Administrator rights are needed" | Right-click the app → Run as administrator |
| ffmpeg cannot be installed | `winget` missing — install ffmpeg manually, see above |
| Auto-start reported but no task exists | Task creation needs administrator rights |
| `pyinstaller is not recognized` | Use `python -m PyInstaller` |
| "Do not run from System32" | `cd` to the folder holding the script first |

---

## Useful commands

```
tasklist | findstr ffmpeg                     what is running
type D:\LiveStreaming\logs\<camera>.log       why it is failing
D:\LiveStreaming\stop_all_cameras.bat         stop everything
D:\LiveStreaming\check_cameras.bat            report on every camera
tracert -h 2 8.8.8.8                          local or push?
curl -v telnet://stream.norisvue.com:1935   can we reach the server?
```
