# NORIS CCTV — Installation

Server setup takes about fifteen minutes and is done once.

---

## What you need

- Web hosting with PHP 8.0+ and MySQL 5.7+ (or MariaDB 10.2+)
- The `openssl` and `pdo_mysql` PHP extensions (standard on cPanel)
- Node.js 18+ on your own machine, to build the frontend
- A Windows PC at each camera site

---

## 1 · Database

In phpMyAdmin, create a database, select it, open the **SQL** tab, and paste the
contents of `backend/database/schema.sql`. Press **Go**.

This creates six tables: companies, users, refresh_tokens, dvrs, cameras and
event_logs.

---

## 2 · Backend

Upload the `backend/` folder to your site, for example:

```
public_html/cctv.example.com/backend/
```

Open `backend/config/config.php` and set:

```php
'db' => [
    'name' => 'your_database',
    'user' => 'your_db_user',
    'pass' => 'your_db_password',
],
'jwt'    => ['secret' => 'a long random string, 32+ characters'],
'crypto' => ['key'    => 'a different long random string'],
```

Both secrets should be long and random. Changing `crypto.key` later makes
existing recorder passwords unreadable, so set it once and keep it safe.

Verify by visiting:

```
https://cctv.example.com/backend/health
```

You should see `{"success":true,"data":{"status":"ok",...}}`.

If you get a 404, confirm `.htaccess` uploaded (it starts with a dot and is often
hidden) and that your host allows `mod_rewrite`.

---

## 3 · Frontend

```bash
cd frontend
npm install
npm run build
```

Upload the contents of `frontend/dist/` to your web root.

If the API is on a different domain, create `frontend/.env` before building:

```
VITE_API_BASE=https://cctv.example.com/backend
```

Add an `.htaccess` beside `index.html` so page refreshes work:

```apache
RewriteEngine On
RewriteCond %{REQUEST_FILENAME} !-f
RewriteCond %{REQUEST_FILENAME} !-d
RewriteRule ^ index.html [L]
```

---

## 4 · First account

Open your website, click **Create an account**, and enter your company details.
That first account is the owner.

---

## 5 · The setup tool

On any Windows PC with Python 3.10+ installed (tick *Add Python to PATH* during
Python's install), double-click:

```
tools/build_exe.bat
```

It produces `tools/dist/NorisCameraSetup.exe`. That single file is all a site PC
needs — Python isn't required there.

---

## 6 · Each camera site

1. Copy `NorisCameraSetup.exe` to the PC at the site
2. Right-click → **Run as administrator**
3. Sign in, enter the camera details, click **Set up and start**

---

## Making sites reachable remotely

Video is served from each site's PC, so viewers must be able to reach it.

Check the connection type on the site PC:

```
tracert -h 2 8.8.8.8
```

**Second hop is a normal public address** — the site has its own public IP.
Forward port 8080 on the router to the site PC, give the PC a fixed local
address, and set the recorder's *Public IP* to the site's public address.

**Second hop is `10.x` or `100.64–127.x`** — the connection is shared with other
customers and port forwarding cannot work. Push the stream to a server with a
public address instead, and point the recorder at that server.

### HTTPS

If your website is served over `https://`, browsers refuse to load `http://`
video. Either install an SSL certificate for the site's address and set the
recorder's scheme to `https`, or serve the stream through a server that already
has HTTPS.

---

## Security checklist

- [ ] `jwt.secret` and `crypto.key` changed from their defaults
- [ ] Database user has access to only this database
- [ ] Website served over HTTPS
- [ ] Each person has their own login, with the lowest role they need
- [ ] Recorder passwords changed from the manufacturer defaults
