# Connector: login page (localhost:5500) <-> business side (localhost:5000)

```
browser: login page :5500 --/auth/*--> GATEWAY :5001 --> business side :5000 (Flask, forecasts, DB)
browser: business pages  --------------/api/*---------^   (pages and API both come through :5001)
```
* **Register/login** go to the gateway, which keeps accounts (hashed passwords) and, for a restaurant/bakery, creates its row in the business database. NGOs get an account only (there is no NGO side yet).
* After login a business user is sent to `:5001/handoff.html`, which stores the token and opens the business overview.
* The gateway adds the signed-in `business_id` to every business call, so the pages cannot reach another business's data.

## Run
```
pip install -r requirements.txt  (plus ../business-side/api/requirements.txt)
python start_all.py --with-login          # trains the model / seeds the DB only if missing, then starts 5000, 5001, 5500
python install_into_login_page.py         # once: login page now uses the gateway (--undo reverts)
```
Open http://localhost:5500/register.html. `python test_connector.py` runs 38 end-to-end checks.

| Setting (env var) | Default |
|---|---|
| FRIN_GATEWAY_PORT / FRIN_BUSINESS_URL | 5001 / http://127.0.0.1:5000 |
| FRIN_LOGIN_ORIGINS / FRIN_LOGIN_URL | localhost:5500 and 127.0.0.1:5500 / .../login.html |
| FRIN_BUSINESS_DB | business-side/api/instance/foodrescue.db |
| FRIN_SECRET | generated once into data/.secret |

## Faults found on the business side (all reproduced by running it)
1. **No access control (serious).** Any caller can read or change any business's data by changing `business_id`; `POST /api/offers/<id>/cancel` does not check ownership. *Gateway fixes this for traffic through it; the business port 5000 must not be exposed.*
2. **Crashes (HTTP 500):** `PUT /api/business/profile` with null pickup times; `/api/sales/bulk` with a non-object row; `/api/offers` with a JSON array; quantities above 2^63. *Gateway blocks these inputs.*
3. **Pickup times not validated:** `"ab:cd"` to `"zz:zz"` is saved (only length 5 and string order are checked). *Gateway enforces HH:MM.*
4. **One wrong date ruins a business.** A sale dated 2026-12-01 moves "latest sales date" for the whole business; overview and forecasts then run on empty history (one item, 1 of 28 days). Future-date check uses the server's today, not the data. *Not fixed: needs a rule in `app.py` (e.g. reject dates far beyond the latest sale).*
5. **`seed_db.py` runs `drop_all()`**: re-running it erases every registered business, offer and sale. `start_all.py` never re-seeds; login refuses with a clear message if a business row has vanished.
6. **Run-from path trap:** `demand_model.joblib` and the DB are located relative to the current folder, while the README says to run from the folder holding the model (that is `business-side/`, but `app.py` lives in `api/`). `demand_model.joblib` is not in the repo at all. `start_all.py` handles both.
7. **New businesses are dead ends:** no endpoint creates items, so a new business can never add sales. *Connector adds `POST /api/items` (no UI form yet).*
8. **GET writes to the database:** every `/api/predictions/surplus` call inserts a `predictions` row (3 calls = 3 rows).
9. **Forecast with no history is silent:** a date before the data (e.g. 2020-01-01) returns a prediction of 0.4 instead of an error; missing days count as zero demand.
10. **Deployed model is stale:** `train_forecast.py` saves the model fitted only through 2022-07-25 (`trained_through`), never refit on the validation and test weeks that follow, although data runs to 2022-09-30.
11. **CORS open to every website** (`CORS(app)`); `app.run(debug=True)` in `__main__`. `test_api.py` fails confusingly if `instance/foodrescue.db` is missing and hard-codes 12 items and 30 Sep 2022.
12. Smaller: bakery is closed most Wednesdays but the model has no closure feature (it forecasts 24.6 baguettes for Wed 2022-10-05); `api.js` sends 401s to a `login.html` that does not exist on that server (gateway redirects it); business pages have no logout link.

Checked and fine: lag features in training match serving (no train/serve skew), the 27 existing API tests pass.

## Not done
Passwords/tokens are for local use (token in localStorage, HTTP). Before real deployment: HTTPS, restrict port 5000 to the gateway, fix items 4 and 5 in the business code, add a UI form for items.
