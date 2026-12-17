# Member 1: business side (data, forecasting, API and 7 pages)

## Run it (in the folder that holds demand_model.joblib and training_daily.csv)
    pip install -r requirements.txt
    python seed_db.py training_daily.csv      # creates foodrescue.db with a demo business (id 1) and simulated inventory
    python test_api.py                         # 27 checks, should end with "27 checks passed"
    flask --app app run                        # then open http://127.0.0.1:5000/

demand_model.joblib comes from train_forecast.py (the calendar + lags model). Re-run that script if you change the data.

## Pages (web/), all served by Flask at the root
| Page | File |
|---|---|
| Landing | index.html |
| Business Overview | business_overview.html |
| Business Profile | business_profile.html |
| Sales & Inventory (with CSV upload) | sales_inventory.html |
| Demand Forecast | demand_forecast.html |
| Predicted Surplus (publish offers) | predicted_surplus.html |
| Offers & Pickups | offers_pickups.html |
Shared: style.css, api.js. Each page has its own small JS file. Charts use Chart.js from the jsDelivr CDN.

## Endpoints
    GET  /api/items?business_id=
    GET  /api/history?business_id=&item_id=&days=
    POST /api/sales            POST /api/sales/bulk            POST /api/inventory
    GET  /api/predictions/surplus?business_id=&item_id=&date=[&stock=]
    GET  /api/predictions/week?business_id=&item_id=
    GET  /api/predictions/surplus-all?business_id=&date=
    POST /api/offers           (publish an offer from predicted surplus)
    GET  /api/business/overview?business_id=

## Hand-offs (see member2_stub.py)
member2_stub.py holds TEMPORARY stand-ins for tables and endpoints owned by others, so the pages work today:
- Member 2: donation_offers, reservations, pickups, GET /api/offers, POST /api/offers/<id>/cancel, GET /api/pickups
- Member 3: businesses table + GET/PUT /api/business/profile, GET /api/reports/impact, login/JWT, shared layout
Delete the stub when the real versions exist. Field names follow the SDD, so the pages should need few changes.
Member 3: add @jwt_required() and a role guard to every route, and replace renderNav() in api.js with the shared header.

## Things to say in the report
- Training data is a public French bakery dataset (2021-2022); Indian holidays and Bangalore weather did not improve it (they are for the Indian setting, not French sales).
- Inventory is SIMULATED (about 115% of the previous week's average sales, plus noise). No public dataset records leftover stock.
- Accuracy figures are measured on held-out periods (train_forecast.py, rolling_validation.py). Do not state a general accuracy.
- Forecasts reach at most 7 days past the latest sales record.
- "Today" in the demo is the latest sales date (30 Sep 2022), because the data ends then.
