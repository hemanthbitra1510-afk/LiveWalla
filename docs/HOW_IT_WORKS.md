# How NORIS CCTV works

Read this once. Most problems become obvious when you know which of the three
pieces is at fault.

---

## The three pieces

```
   CAMERA                SITE PC                        VIEWER
  ┌────────┐          ┌────────────┐                  ┌────────┐
  │        │  RTSP    │  ffmpeg    │   video          │browser │
  │        ├─────────►│  converts  ├─────────────────►│        │
  └────────┘          └────────────┘                  └────────┘
                            ▲                              ▲
                            │                              │
                      never talks to               asks the website
                       the website                 where to look
                                                          │
                                                   ┌──────────────┐
                                                   │   WEBSITE    │
                                                   │ stores which │
                                                   │ cameras exist│
                                                   │ and their    │
                                                   │ addresses    │
                                                   └──────────────┘
```

**The website never carries video.** It stores a list of cameras and where to
find each one. The viewer's browser fetches the video directly.

That single fact explains a lot:

- The website can run anywhere, on any address
- A camera can be "in" the website and still show nothing, if the video isn't
  being produced
- Video can be streaming perfectly and still not appear, if the website holds
  the wrong address

---

## Two ways video reaches viewers

Which one a site uses depends on whether the outside world can reach it.

### Local — the site is reachable

```
Camera ──► site PC ──► writes .m3u8 and .ts files ──► IIS serves them ──► viewer
```

Preferred wherever it works. No upload bandwidth consumed, lower delay, and it
keeps working even if the site's internet drops (for viewers on the same
network).

Requires a public address and port 8080 forwarded to the PC.

### Push — the site is not reachable

```
Camera ──► site PC ──► sends out to streaming server ──► viewer
```

The PC makes an **outgoing** connection, which works from anywhere. Needed when
the internet provider shares one address among many customers, so nothing
outside can reach in.

Costs upload bandwidth continuously and adds delay.

### Telling which you need

On the site PC:

```
tracert -h 2 8.8.8.8
```

Look at the second hop:

| Second hop | Meaning | Mode |
|---|---|---|
| A normal public address | The connection is yours | Local |
| `10.x.x.x` | Shared by the provider | Push |
| `100.64` – `100.127.x.x` | Shared by the provider | Push |
| `172.16` – `172.31.x.x` | Shared by the provider | Push |

The setup tool runs this check itself when Delivery is left on *Detect
automatically*.

---

## The naming rule

Three things must match exactly, or the video cannot be found:

```
folder on the PC   =   URL path   =   stream name in the website

  cam1                  /cam1/          cam1
```

The setup tool keeps them in step. If you edit anything by hand, keep all three
aligned.

Stream names are unique **per company**. Two different customers can both have
a camera called `cam1`; one customer cannot have two.

---

## What lives where

### On the site PC

```
D:\LiveStreaming\
├── web.config                  IIS settings (local mode only)
├── start_<camera>.bat          the streaming script
├── start_<camera>.vbs          runs it without a console window
├── record_<camera>.bat         the recording script (if recorded)
├── record_<camera>.vbs         runs it without a console window
├── stop_all_cameras.bat        stops every camera
├── logs\
│   ├── <camera>.log            ffmpeg output — read this when stuck
│   └── <camera>_rec.log        the recorder's errors, if any
├── recordings\                 never served to the web (own web.config)
│   └── <camera>\
│       ├── 2026-12-02_10-20-00.mkv   one file per 10 minutes
│       └── …
└── <camera>\                   live video files (local mode only)
    ├── index.m3u8
    └── index123.ts …
```

In push mode there is no live camera folder — the live stream goes straight
out. Recordings, if the camera is recorded, are always kept on this PC.

---

## Recording and playback

The setup tool can also record each camera on the site PC, so it can be played
back later from the **Playback** tab. Choose how long to keep recordings when
adding the camera (**Record**: off, 1, 2, 3, 7, 15 or 30 days), or change it
later on the Playback tab (**Record on this PC**, then **Save**).

```
Camera ──RTSP──► ffmpeg (live)      ──► website           unchanged
       └─RTSP──► ffmpeg (recorder)  ──► recordings\<camera>\*.mkv
```

The recorder is a separate program from the live stream, so recording never
affects what viewers see:

- It copies the camera's video as it arrives (`-c copy`): no re-encoding,
  almost no CPU, full camera quality. It records the same stream, Main or Sub,
  that was chosen for live.
- Starting, stopping or changing it never restarts the live stream.
- Playback reads files from disk, not from the camera, and decodes on at most
  two CPU threads, so the live stream keeps the rest of the CPU.

Every ten minutes the recorder deletes files older than the days chosen. If
the disk drops below 5 GB free anyway, it overwrites like a DVR: the oldest
recordings of any camera on the PC are deleted first, until 5 GB is free
again. Each camera's newest file is always kept, so recording never stops,
playback always has the latest footage, and the live stream always has room.

Recordings are video only (no audio), like the live stream. Size depends on the
camera: roughly 20–90 GB per camera per day on Main, 3–10 GB on Sub.

The recorder makes its own connection to the camera. Most cameras allow
several, but if a camera starts refusing connections, set it to Sub or record
fewer cameras from the same recorder.

### In the database

| Table | Holds |
|---|---|
| `companies` | One row per customer |
| `users` | Logins, scoped to a company |
| `dvrs` | Sites: where viewers fetch video from |
| `cameras` | Cameras: name, IP, channel, stream name |
| `refresh_tokens` | Sessions |
| `event_logs` | Audit trail |

A **recorder** in the website means "a site's delivery point". Its
`public_ip`, `http_port` and `site_scheme` are what the app uses to build the
address viewers request.

---

## Video settings, and why

The streaming script uses these deliberately:

| Setting | Reason |
|---|---|
| `scale=-2:720` | 1080p is more than monitoring needs and strains both the encoder and every browser showing it. The single biggest cause of jerky playback. |
| `-b:v 2000k -maxrate 2000k` | A steady rate arrives evenly. Uncapped, it spikes when something moves, and the spikes arrive late. |
| `-g 50 -keyint_min 50` | A keyframe every 2 seconds, exactly matching the segment length, so no segment begins mid-picture. |
| `-bf 0` | No frame reordering, which some servers cannot segment cleanly. |
| `-c:v libx264` (not copy) | Copying is cheaper but only looks smooth when the camera's own keyframes happen to land on segment boundaries. Often they don't. |

The number to watch in the log is `speed=`. At or above `1.0x` the PC is keeping
up. Below it, the picture will stutter no matter what else is tuned.

---

## Roles

| Role | Can |
|---|---|
| Viewer | Watch cameras |
| Manager | Watch, add and edit cameras and sites |
| Owner | Everything, including managing users |
