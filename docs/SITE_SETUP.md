# Setting up a camera site

What to do at a customer's premises. Server installation is covered separately
in `INSTALL.md`.

---

## Before you go

Take with you:

- `NorisCameraSetup.exe`
- The customer's owner login for the website
- The camera passwords

On site you will need a Windows PC that stays switched on, connected to the
same network as the cameras.

---

## The short version

1. Copy `NorisCameraSetup.exe` to the PC
2. **Right-click → Run as administrator**
3. Sign in
4. Fill in the camera, or press **Scan** to find them
5. **Set up and start**
6. Repeat for each camera — the form stays open

Administrator rights matter. Without them the tool cannot install ffmpeg or
IIS, cannot open the firewall, and cannot register cameras to start at boot.
It will carry on regardless and leave a half-finished install.

---

## The fields

| Field | What to enter |
|---|---|
| Site | *+ New site* for the first camera, then pick it for the rest |
| Site name | How it appears to the customer, e.g. "Head Office" |
| Camera name | What the customer sees, e.g. "Front Gate" |
| IP address | The camera's own address, or **Scan** to find it |
| Username / Password | The camera's login, not the website's |
| Brand | Determines the address format used to reach the camera |
| Channel | Which recorder channel, if the camera sits behind one |
| Quality | **Main** for full resolution, **Sub** if the PC struggles |
| Delivery | Leave on *Detect automatically* |
| Save to | `D:\LiveStreaming`, or `C:\` if there is no D: drive |

Press **Test camera** before setting up. It confirms the address and password
and reports the video format.

---

## What "Delivery" decides

**Detect automatically** checks how the site connects and picks for you.

**Local** — video is served from this PC. Better wherever it works: no upload
bandwidth, lower delay. Needs the site to be reachable from outside, which
means a public address and port 8080 forwarded to this PC.

**Via streaming server** — the PC sends video out. Needed when the internet
provider shares one address among many customers. Uses upload bandwidth
continuously.

To check by hand:

```
tracert -h 2 8.8.8.8
```

A `10.x` or `100.64–127.x` second hop means push mode.

---

## What the tool does

1. Installs ffmpeg if missing
2. Installs and configures IIS, if the site is served locally
3. Opens the firewall
4. Tests the camera
5. Creates the site and camera in the website
6. Writes the streaming script and a launcher that runs without a window
7. Registers it to start after a restart
8. Starts streaming

The activity panel shows each step. Anything that fails is stated plainly, and
nothing is changed on the website if the camera cannot be reached.

---

## Adding more cameras

The form stays open. After a camera goes live it clears the name, moves the
channel on, and keeps the site selected. Each camera appears in the list on the
right.

Within one company:

- Camera **names** must differ
- Camera **IP addresses** must differ
- The same site can hold as many cameras as you like

---

## Local mode: making the site reachable

Serving from the PC only helps if viewers can reach it.

1. Give the PC a fixed address on the network — set a DHCP reservation on the
   router so it does not change
2. Forward port 8080 on the router to that PC
3. In the website, set the site's Public IP to the premises' public address
4. Test from a phone on mobile data:
   `http://<public address>:8080/<stream name>/index.m3u8`

### If the website uses HTTPS

Browsers refuse to load `http://` video inside an `https://` page. Either
obtain a certificate for the site's address and set its scheme to `https`, or
use push mode, which is already served over HTTPS.

---

## Several PCs at one site

Two PCs sharing one public address need different ports — 8080 on the first,
8081 on the second — with a forwarding rule for each. Each gets its own site
entry in the website.

Cameras at **different** premises can all use 8080, because their public
addresses differ.

---

## Before you leave

- [ ] Every camera visible in Live View
- [ ] `tasklist | findstr ffmpeg` shows **one** process per camera, **two** for
      each camera that is also recorded on this PC
- [ ] For recorded cameras, the Playback tab shows **● Recording** a minute after setup
- [ ] Restart the PC, wait two minutes, confirm cameras return on their own
- [ ] Tested from outside the premises, if remote viewing was promised
- [ ] Customer knows `stop_all_cameras.bat` exists and what it does

Cameras run without visible windows. To confirm one is alive:

```
tasklist | findstr ffmpeg
```

or run `check_cameras.bat`, which reports on all of them.

---

## Leave behind

Tell the customer:

- Cameras start on their own after a power cut — nothing to do
- Nothing needs to be left open on screen
- `D:\LiveStreaming\stop_all_cameras.bat` stops everything if ever needed
- `D:\LiveStreaming\logs\` holds the record if a camera stops working
- Recordings are in `D:\LiveStreaming\recordings\`, kept for the days chosen,
  and play back from the Live Walla app's Playback tab
