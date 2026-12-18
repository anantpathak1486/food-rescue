"""One command to run everything:   python start_all.py [--with-login]

 1. makes sure the business side has its model (trains it if demand_model.joblib is missing) and database (seeds it only if missing, never re-seeds)
 2. starts the business side on 127.0.0.1:5000 (from its api/ folder, which it needs as the working directory)
 3. starts the gateway on 127.0.0.1:5001
 4. with --with-login, also serves the login page on localhost:5500
Ctrl-C stops all of them."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

from config import ROOT, Settings

BIZ = ROOT / "business-side"
API = BIZ / "api"
LOGIN = ROOT / "login-page" / "frin-static"


def prepare():
    model = API / "demand_model.joblib"
    if not model.exists():
        if not (BIZ / "demand_model.joblib").exists():
            print("Training the demand model (about a minute)...")
            subprocess.run([sys.executable, "train_forecast.py", "training_features.csv"], cwd=BIZ, check=True)
        shutil.copy2(BIZ / "demand_model.joblib", model)
    db = API / "instance" / "foodrescue.db"
    if not db.exists():
        print("Creating and seeding the business database...")
        subprocess.run([sys.executable, "seed_db.py", str(BIZ / "training_daily.csv")], cwd=API, check=True)
    else:
        print("Business database found; leaving it as it is (seed_db.py would erase every registered business).")


def wait(url, name):
    for _ in range(40):
        try:
            if requests.get(url, timeout=1).ok:
                return
        except requests.RequestException:
            time.sleep(0.5)
    sys.exit(f"{name} did not start. Check the messages above.")


def main():
    st = Settings()
    prepare()
    procs = [subprocess.Popen([sys.executable, "-m", "flask", "--app", "app", "run", "--host", "127.0.0.1", "--port", "5000"], cwd=API)]
    try:
        wait("http://127.0.0.1:5000/api/health", "Business side")
        procs.append(subprocess.Popen([sys.executable, "gateway.py"], cwd=Path(__file__).parent))
        wait(f"http://127.0.0.1:{st.gateway_port}/auth/health", "Gateway")
        if "--with-login" in sys.argv:
            procs.append(subprocess.Popen([sys.executable, "-m", "http.server", "5500", "--bind", "127.0.0.1"], cwd=LOGIN))
        print(f"\nLogin page : http://localhost:5500/register.html  (run with --with-login, or serve login-page/frin-static yourself)"
              f"\nGateway    : http://localhost:{st.gateway_port}\nBusiness   : http://127.0.0.1:5000 (internal)\nCtrl-C to stop.")
        procs[0].wait()
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
