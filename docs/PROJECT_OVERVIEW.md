# NORIS CCTV

**Multi-site camera monitoring, delivered through the browser**

Noris Solutions · Hyderabad
Version 2.0

---

## Overview

NORIS CCTV lets an organisation watch every camera across every one of its
premises from a single web address, on any device, without installing
software.

Conventional CCTV keeps each site isolated. Footage lives on a recorder in a
cupboard, and viewing it means either standing in front of that recorder or
wrestling with a manufacturer's application that only works on one operating
system and only inside that building. An organisation with five sites ends up
with five separate systems and no unified view.

NORIS CCTV places a thin layer over the equipment already installed. Cameras
and recorders stay exactly where they are; what changes is that their video
becomes reachable through an ordinary web page, organised by site, with
accounts and permissions managed centrally.

---

## The problem it addresses

| Common situation | Consequence |
|---|---|
| Each site has its own recorder and software | No single view; staff learn several systems |
| Manufacturer apps are Windows-only | Nothing works from a phone or a Mac |
| Remote viewing needs port forwarding per site | Sites on shared broadband cannot be reached at all |
| Camera credentials shared to grant access | Anyone who can watch can also reconfigure |
| Mixed brands across sites | Each behaves differently; nothing is consistent |

Organisations that grow by adding branches accumulate these problems site by
site. The cost is rarely the equipment — it is the time spent working around
five incompatible systems.

---

## How it works

Three components, each with a clearly separated job.

```
   CAMERAS                SITE COMPUTER              VIEWERS
                       ┌──────────────────┐
  ┌─────────┐          │  converts video  │        ┌───────────┐
  │ existing│─────────►│  to a browser-   │───────►│  browser  │
  │ cameras │  RTSP    │  readable format │        │ any device│
  └─────────┘          └──────────────────┘        └───────────┘
                                                         ▲
                                                         │ asks where to look
                                                  ┌──────────────┐
                                                  │   PLATFORM   │
                                                  │ accounts,    │
                                                  │ sites,       │
                                                  │ cameras      │
                                                  └──────────────┘
```

**Existing cameras** are used as they are. No replacement, no rewiring.

**A computer at each site** converts the camera feed into a format browsers
understand. This is an ordinary Windows PC — often one already on site — and
the conversion runs invisibly in the background.

**The platform** holds accounts, sites and cameras, and tells each viewer where
to find the video. It never carries the video itself, which keeps it
lightweight and means bandwidth costs do not rise with the number of cameras.

---

## Capabilities

### Live viewing

Cameras are grouped by site and presented as a wall that can be shown one, four,
nine or sixteen at a time. A search filters by camera or site name. Streams
recover on their own after a network interruption without anyone reloading the
page.

### Multi-site by design

Every record is scoped to a customer, and every query is filtered accordingly.
One login covers all of an organisation's premises, and cameras group
automatically by location.

Two customers may use identical camera names without conflict — a practical
necessity when serving many organisations from one platform.

### Access control

Three roles:

| Role | Permitted |
|---|---|
| Viewer | Watch cameras |
| Manager | Watch, and manage cameras and sites |
| Owner | All of the above, plus managing people |

Camera passwords are never exposed to viewers. Staff receive their own account
rather than the recorder's credentials, so access can be withdrawn for one
person without changing anything on the equipment.

### Automated installation

A single application performs a site installation end to end: it installs the
components it needs, finds cameras on the network, verifies credentials,
configures the web server, opens the firewall, registers the camera on the
platform, and starts streaming. Cameras resume automatically after a power
failure.

An installer signs in, enters the camera details, and presses one button.

### Works where the internet does not cooperate

Many premises in India are connected through shared addressing, which makes
conventional remote access impossible — there is no address to connect to.

The system detects this and switches delivery method automatically. Sites with
their own address serve video directly, which is faster and uses no upload
bandwidth. Sites without one send their video outward to a relay server, which
works from anywhere. Neither requires the customer to understand the
difference.

### Audit trail

Sign-ins and every change to a site, camera or user account are recorded with
the person and time, and shown on the dashboard.

---

## Benefits

**One view of everything.** Every camera at every site behind a single login,
grouped by location.

**No software to install.** It runs in a browser. Phones, tablets, Windows,
Mac — anything with a modern browser.

**Existing equipment is retained.** The system works with Dahua, Hikvision, CP
Plus, Uniview, Secureye and generic ONVIF cameras. Nothing needs replacing.

**Predictable running cost.** Video travels directly from site to viewer rather
than through the platform, so adding cameras does not increase server or
bandwidth costs.

**Installation is repeatable.** What used to be an afternoon of configuration
becomes a few minutes per camera, performed identically at every site
regardless of brand.

**Access is properly controlled.** Individual accounts with defined roles,
revocable without touching the cameras.

**Resilient without attention.** Streams restart after interruptions and
cameras return by themselves after a power cut.

---

## Technical specification

### Platform

| Component | Technology |
|---|---|
| Interface | React with Vite |
| Server | PHP 8, no framework dependencies |
| Database | MySQL 8 / MariaDB 10.2+ |
| Video delivery | HLS, played by hls.js |
| Authentication | JWT with rotating refresh tokens |
| Credential storage | AES-256-GCM |
| Password storage | bcrypt |

Deliberately dependency-free on the server: no Composer, no vendor directory,
nothing to keep patched beyond PHP itself. It runs on standard shared hosting.

### Site software

| Component | Purpose |
|---|---|
| ffmpeg | Converts camera video for browsers |
| IIS | Serves video, where the site is reachable directly |
| Setup application | Automates the entire installation |

### Video handling

Streams are standardised to 720p at a capped 2 Mbit/s with keyframes aligned to
segment boundaries. This is chosen for consistency of delivery rather than
maximum quality: uncapped high-resolution streams arrive unevenly and appear to
stutter, particularly when several are shown at once.

Cameras using H.265 are converted automatically, since browsers cannot display
that format.

---

## Requirements

### Per site

- Windows PC that remains switched on, on the same network as the cameras
- 2 GB RAM, roughly one processor core per camera
- Cameras reachable over RTSP with known credentials

### Platform

- Web hosting with PHP 8 and MySQL
- A domain name, preferably with an SSL certificate

### Network

Sites with their own public address perform best: one forwarded port, and video
travels directly to viewers.

Sites on shared addressing use the relay method, which needs roughly 2 Mbit/s
of upload capacity per camera.

---

## Security

Camera credentials are encrypted before storage and never returned to a
browser. Viewers see video; they never receive the means to reach the camera
directly.

Sessions use short-lived access tokens renewed silently in the background, with
refresh tokens stored hashed and individually revocable.

Every database query is scoped by customer, so one organisation's data cannot
be reached from another's account, whatever the request.

Sign-in gives the same response for an unknown account and a wrong password, so
the system cannot be used to discover which addresses are registered.

---

## Present scope

The current release covers live viewing. Recorded playback is not included.

This reflects a practical finding rather than an oversight. Retrieval of
recordings over the network is implemented inconsistently across manufacturers,
and several budget recorders advertise the capability while serving live video
in response. Building a dependable playback feature requires either
manufacturer-specific integration or recording independently of the recorder,
and both warrant separate treatment rather than a fragile compromise.

Playback remains on the roadmap.

---

## Roadmap

| | |
|---|---|
| Recorded playback | Retrieval by date and time, with export |
| Mobile applications | Native iOS and Android |
| Motion alerts | Notification on detected activity |
| Health monitoring | Automatic alert when a camera stops |
| Multi-site wall | Cameras from several premises on one screen |

---

## Support

Noris Solutions
Uppal Kalan, Hyderabad, Telangana

Documentation accompanying this release:

| Document | Audience |
|---|---|
| How It Works | Anyone supporting the system |
| Site Setup | Installation engineers |
| Troubleshooting | Support staff |
| Install | Server administrators |
| User Guide | Customers |
