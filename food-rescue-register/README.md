# Food Rescue Intelligence Network: Register and Login (local)

The two-step Register page from the website design document, with a Login page,
an "I'm not a robot" check, and a placeholder home page for each role.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**. Stop with Ctrl+C.

Optional:

| Setting | What it does |
| --- | --- |
| `GEOCODE=off` | Skip turning addresses into latitude/longitude (works offline) |
| `PORT=5050` | Use another port |
| `python app.py create-admin you@example.com 'Password123'` | Make an administrator login |

## What is in it

- **Register**: step 1 role (food business or NGO/shelter), name, email, phone, password with a
  strength meter and a live "email already registered" check. Step 2 shows the fields for the chosen
  role, then the human check. Creates the `users` row and the `businesses` or `ngos` row in one transaction.
- **Login**: email, password, human check. Business goes to `/business`, NGO to `/ngo`, admin to `/admin`.
- **Human check**: runs inside this app, no Google keys. The server draws a distorted code, keeps only a
  signed hash of the answer, and issues a one-time proof when you type it correctly. Register and Login
  both refuse to run without a fresh proof. A hidden honeypot field catches simple bots.
- **Security**: Werkzeug password hashing, login by HttpOnly JWT cookie with CSRF protection, rate limits
  (register 10/hour, login 5/minute), server-side validation of every field, accounts deactivated rather than deleted.

## Files

```
app.py            Flask app, models, API, page routes
captcha.py        the "I'm not a robot" logic
static/           HTML pages, css/styles.css, js/ (api, captcha, register, login, dashboard)
instance/         created on first run: SQLite database and secret key (keep out of Git)
```

Data is stored in `instance/food_rescue.db` (SQLite). Set `DATABASE_URL` to a Neon connection string to use PostgreSQL.

## Notes

- Fonts load from Google Fonts when online and fall back to system fonts offline.
- Address geocoding uses GeoPy with OpenStreetMap's Nominatim, so it needs internet. If it fails, the account is
  still created without coordinates and the home page shows a notice.
- The human check keeps its used-token list in memory, which is right for one local process. If you run several
  workers later, move it to the database or Redis.
- The check is image-only. Before wider use, add an audio or alternative option for people who cannot read the picture.
