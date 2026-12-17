# SUR+CONNECT: Register and Login

Plain HTML, CSS and JavaScript. No Flask, no installs, no VS Code extensions.

## Run it

Easiest: open the folder in VS Code and double-click `register.html` in your file explorer
(it opens in your browser). Nothing else is needed.

Optional: from this folder, `python -m http.server 5500`, then open http://localhost:5500/register.html

## Pages

| File | What it is |
| --- | --- |
| `register.html` | Two-step registration: food business or NGO/shelter, then role-specific details and the "I'm not a robot" check |
| `login.html` | Email, password and the same human check |
| `dashboard.html` | Placeholder home for the signed-in user (stands in for Business Overview / NGO Overview) |

## Files

```
css/styles.css   all styling (dark theme taken from the SUR+CONNECT logo)
img/             logo-mark.png (cut from your logo, transparent) and favicon.png
js/store.js      the stand-in "back end": accounts and sessions kept in the browser (localStorage)
js/captcha.js    the "I'm not a robot" check (picture drawn on a canvas)
js/register.js, login.js, dashboard.js, common.js
```

## What to know

- Accounts exist only in this browser. Clearing site data deletes them. To reset, open the browser dev tools,
  Application tab, Local Storage, and delete `frin_users` and `frin_session`.
- Passwords are stored as salted PBKDF2 hashes, never as plain text.
- The human check and login run in the visitor's browser, so they stop casual form-filling bots but are not real
  security. They become real once the Flask API exists.
- When you build that API, change only the function bodies in `js/store.js` (`register`, `login`, `me`, `logout`,
  `emailAvailable`) to `fetch()` calls. They already return `{ ok, status, data }`. The pages stay as they are.
- Address-to-coordinates uses OpenStreetMap and needs internet. If it fails, the account is still created and the
  dashboard shows a notice. Fonts also load from Google Fonts when online and fall back to system fonts offline.
- The check is image-only. Add an audio or other option before wider use.
