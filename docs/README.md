# Documentation

| Read this | When |
|---|---|
| [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) | What the system is, what it does, and why. Suitable for clients. |
| [HOW_IT_WORKS.md](HOW_IT_WORKS.md) | First. Explains the three pieces and why things fail. |
| [INSTALL.md](INSTALL.md) | Setting up the server, once. |
| [SITE_SETUP.md](SITE_SETUP.md) | At a customer's premises, installing cameras. |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Something is not working. |
| [USER_GUIDE.md](USER_GUIDE.md) | Hand to the customer. |

---

## Quickest answers

**A camera shows nothing**

```
tasklist | findstr ffmpeg
type D:\LiveStreaming\logs\<camera>.log
```

Two processes for one camera is a fault in itself — see Duplicate processes in
the troubleshooting guide.

**Does this site need push mode?**

```
tracert -h 2 8.8.8.8
```

Second hop `10.x` or `100.64-127.x` means yes.

**Stop everything on a site PC**

```
D:\LiveStreaming\stop_all_cameras.bat
```

**Report on every camera**

```
D:\LiveStreaming\check_cameras.bat
```
