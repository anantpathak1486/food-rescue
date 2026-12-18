"""Point the login page at the connector (and undo it).

    python install_into_login_page.py            # install
    python install_into_login_page.py --undo     # restore the original, browser-only version

Install copies frontend/store.remote.js over login-page/frin-static/js/store.js (original kept as store.local.js)
and adds 3 lines to dashboard.js so a signed-in business user is sent on to the business pages.
Safe to run twice."""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "login-page" / "frin-static" / "js"
STORE, LOCAL, REMOTE = JS / "store.js", JS / "store.local.js", Path(__file__).resolve().parent / "frontend" / "store.remote.js"
DASH = JS / "dashboard.js"
MARK = "/* frin-connector */"
HOOK = (MARK + "\n  if (u.role === \"BUSINESS\" && store.appUrl && store.appUrl()) { location.replace(store.appUrl()); return; }\n")
ANCHOR = "  const p = u.profile || {};\n"


def install():
    if not LOCAL.exists():
        shutil.copy2(STORE, LOCAL)
    shutil.copy2(REMOTE, STORE)
    text = DASH.read_text()
    if MARK not in text:
        if ANCHOR not in text:
            sys.exit("dashboard.js has changed; add the redirect by hand (see README).")
        DASH.write_text(text.replace(ANCHOR, HOOK + ANCHOR, 1))
    print("Login page now uses the connector. Original saved as js/store.local.js.")


def undo():
    if LOCAL.exists():
        shutil.copy2(LOCAL, STORE)
        LOCAL.unlink()
    text = DASH.read_text()
    DASH.write_text(text.replace(HOOK, ""))
    print("Login page restored to the browser-only version.")


undo() if "--undo" in sys.argv else install()
