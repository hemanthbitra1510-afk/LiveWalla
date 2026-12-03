# NORIS CCTV — User Guide

A plain-English guide for the people who use the system day to day.

---

## Signing in

Go to your NORIS CCTV web address and enter your email and password.

First time? Click **Create an account** and enter your company name, your name,
an email and a password. That makes you the owner of the account.

---

## Watching cameras

Click **Live View**. Cameras are grouped by site, so all the cameras at one
location appear together.

- The buttons marked **1 / 4 / 9 / 16** change how many cameras fit on screen
- The search box filters by camera or site name
- A red **LIVE** dot means video is arriving

If a camera says *Stream unavailable*, the small streaming program on that site's
PC has stopped. Someone at the site needs to restart it — the black window on
that PC should be open and showing scrolling text.

---

## Adding a camera

The easy way is the **NORIS Camera Setup** app, run on the PC at the camera site.
It handles everything: it installs what's needed, sets the camera up, and adds it
to your account.

1. Copy `NorisCameraSetup.exe` to the PC at the site
2. Right-click it and choose **Run as administrator**
3. Sign in with your NORIS CCTV account
4. Type the camera's details, or press **Scan network** to find cameras for you
5. Press **Test camera** to confirm it responds
6. Press **Set up and start**

When it finishes, open Live View — your camera is there.

---

## Sites and cameras in the website

**Recorders** is the list of your sites. Each entry represents the DVR, NVR or PC
that cameras connect through. The *Location* you give it is what groups cameras
in Live View.

**Cameras** lists every camera. For each one you can set:

- **Camera name** — what people see, e.g. "Front Gate"
- **Channel** — which recorder channel the camera is on (1, 2, 3…)
- **Quality** — *Main* is full resolution; *Sub* is lighter and smoother on slow
  connections or older PCs
- **Stream name** — a technical name that must match the folder on the site PC.
  Leave it blank and one is generated for you

The **Setup** button on any camera shows the exact folder and command for that
camera, if you'd rather configure the site PC by hand.

---

## Adding people

Owners can add users under **Users**.

| Role | What they can do |
|---|---|
| Viewer | Watch cameras |
| Manager | Watch cameras, add and edit cameras and sites |
| Owner | Everything, including managing users |

---

## Common questions

**Do I need to keep anything running?**
Yes — one small window per camera on the site PC. The setup tool configures it to
start automatically when the PC boots, so normally you don't have to think about
it. If a PC is restarted and someone closes the window, that camera stops.

**Why is my camera lagging?**
Usually an H.265 camera on a slower PC. Edit the camera and change Quality to
**Sub**. It's a smaller picture but far smoother.

**Why did the site's own camera screen go black?**
Cameras allow only a few simultaneous viewers. Setting the camera to **Sub**
quality for streaming leaves the main feed free for the recorder's own display.

**Can two customers use the same camera name?**
Yes. Names only need to be unique within one company.

**Can I watch on my phone?**
Yes — the site works on phones and tablets. You'll need the site to be reachable
from the internet; ask whoever set it up.
