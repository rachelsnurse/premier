import hmac
import json
import os
import secrets
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from flask import Flask, abort, redirect, render_template_string, request, session, url_for
from waitress import serve

from mailer import send_digest
from vinted import find_matches

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
DATA_DIR = Path(os.environ.get("DATA_DIR", "./data"))
SEARCHES_FILE = DATA_DIR / "searches.json"

PAGE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Premier — Vinted roundup</title><style>
body{font:16px system-ui,sans-serif;max-width:900px;margin:3rem auto;padding:0 1rem;color:#222}h1{margin-bottom:.25rem}p.muted{color:#666}form.card,.item{border:1px solid #ddd;border-radius:10px;padding:1rem;margin:1rem 0}label{display:block;font-weight:600;margin:.6rem 0 .2rem}input{box-sizing:border-box;width:100%;padding:.65rem;border:1px solid #aaa;border-radius:6px}button{padding:.65rem 1rem;border:0;border-radius:6px;background:#222;color:white;cursor:pointer;margin-top:.8rem}button.delete{background:#a22} .grid{display:grid;grid-template-columns:repeat(2,1fr);gap:0 1rem}.flash{background:#eef6ff;padding:.8rem;border-radius:6px}.item a{font-weight:600}small{color:#666}@media(max-width:600px){.grid{grid-template-columns:1fr}}
</style></head><body>
<h1>Vinted daily roundup</h1><p class="muted">Manage searches for your daily email (21:00 Europe/Paris).</p>
{% if message %}<p class="flash">{{ message }}</p>{% endif %}
{% for s in searches %}<form class="card" method="post" action="{{ url_for('save_search', search_id=s.id) }}">
<h2>{{ 'Edit search' if s.id else 'Add a search' }}</h2><div class="grid">
<div><label>Search keywords</label><input name="keywords" required value="{{ s.keywords }}" placeholder="e.g. linen blazer"></div>
<div><label>Brand (optional)</label><input name="brand" value="{{ s.brand }}" placeholder="e.g. COS"></div>
<div><label>Size (optional)</label><input name="size" value="{{ s.size }}" placeholder="e.g. 38 / M"></div>
<div><label>Category (optional)</label><input name="category" value="{{ s.category }}" placeholder="e.g. coats"></div>
<div><label>Minimum price in EUR (optional)</label><input name="min_price" type="number" min="0" step="0.01" value="{{ s.min_price }}"></div>
<div><label>Maximum price in EUR (optional)</label><input name="max_price" type="number" min="0" step="0.01" value="{{ s.max_price }}"></div>
<div><label>Vinted market URL</label><input name="market_url" required value="{{ s.market_url or default_market }}" placeholder="https://www.vinted.fr"></div>
</div><button type="submit">Save search</button>{% if s.id %} <button class="delete" formaction="{{ url_for('delete_search', search_id=s.id) }}" formmethod="post">Delete</button>{% endif %}
</form>{% endfor %}
<form class="card" method="post" action="{{ url_for('add_search') }}"><h2>Add a search</h2>
<label>Search keywords</label><input name="keywords" required placeholder="e.g. linen blazer">
<div class="grid"><div><label>Brand (optional)</label><input name="brand"></div><div><label>Size (optional)</label><input name="size"></div><div><label>Category (optional)</label><input name="category"></div><div><label>Minimum price in EUR</label><input name="min_price" type="number" min="0" step="0.01"></div><div><label>Maximum price in EUR</label><input name="max_price" type="number" min="0" step="0.01"></div><div><label>Vinted market URL</label><input name="market_url" required value="{{ default_market }}"></div></div><button type="submit">Add search</button></form>
<form method="post" action="{{ url_for('test_digest') }}"><button type="submit">Send a test roundup now</button></form>
<p><small>Searches read publicly accessible Vinted listing pages only. This app does not log in, defeat CAPTCHAs, or bypass access controls. Availability depends on Vinted's terms and access policies.</small></p>
</body></html>'''


def load_searches():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not SEARCHES_FILE.exists():
        return []
    try:
        data = json.loads(SEARCHES_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        app.logger.exception("Could not read searches file")
        return []


def save_searches(searches):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp = SEARCHES_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(searches, indent=2), encoding="utf-8")
    temp.replace(SEARCHES_FILE)


def login_required():
    if not session.get("authenticated"):
        abort(401)


def form_search(search_id):
    form = request.form
    market = form.get("market_url", "https://www.vinted.fr").strip().rstrip("/")
    if not market.startswith("https://www.vinted."):
        abort(400, "Use an https://www.vinted.<country> market URL")
    def number(field):
        value = form.get(field, "").strip()
        return float(value) if value else None
    return {
        "id": search_id or secrets.token_hex(6),
        "keywords": form.get("keywords", "").strip(),
        "brand": form.get("brand", "").strip(),
        "size": form.get("size", "").strip(),
        "category": form.get("category", "").strip(),
        "min_price": number("min_price"),
        "max_price": number("max_price"),
        "market_url": market,
    }


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        password = os.environ.get("APP_PASSWORD", "")
        if password and hmac.compare_digest(request.form.get("password", ""), password):
            session["authenticated"] = True
            return redirect(url_for("index"))
        return render_template_string('<h1>Sign in</h1><p>Invalid password or APP_PASSWORD is not configured.</p><form method="post"><input type="password" name="password" autofocus><button>Sign in</button></form>'), 401
    return render_template_string('<h1>Sign in</h1><form method="post"><label>App password</label><input type="password" name="password" autofocus><button>Sign in</button></form>')


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def index():
    login_required()
    return render_template_string(PAGE, searches=load_searches(), default_market="https://www.vinted.fr", message=request.args.get("message"))


@app.post("/searches/add")
def add_search():
    login_required()
    searches = load_searches()
    item = form_search(None)
    if not item["keywords"]:
        abort(400, "Keywords are required")
    searches.append(item)
    save_searches(searches)
    return redirect(url_for("index", message="Search added."))


@app.post("/searches/<search_id>")
def save_search(search_id):
    login_required()
    searches = load_searches()
    updated = form_search(search_id)
    if not updated["keywords"]:
        abort(400, "Keywords are required")
    for i, current in enumerate(searches):
        if current["id"] == search_id:
            searches[i] = updated
            break
    else:
        abort(404)
    save_searches(searches)
    return redirect(url_for("index", message="Search updated."))


@app.post("/searches/<search_id>/delete")
def delete_search(search_id):
    login_required()
    searches = load_searches()
    remaining = [s for s in searches if s["id"] != search_id]
    if len(remaining) == len(searches):
        abort(404)
    save_searches(remaining)
    return redirect(url_for("index", message="Search deleted."))


def run_digest():
    searches = load_searches()
    if not searches:
        app.logger.info("No configured searches; skipping roundup")
        return
    matches = find_matches(searches)
    send_digest(matches)
    app.logger.info("Sent roundup with %d listing(s)", len(matches))


@app.post("/test")
def test_digest():
    login_required()
    try:
        run_digest()
        message = "Roundup sent. Check the app logs if no email arrived."
    except Exception as exc:
        app.logger.exception("Test roundup failed")
        message = f"Could not send roundup: {exc}"
    return redirect(url_for("index", message=message))


def main():
    scheduler = BackgroundScheduler(timezone="Europe/Paris")
    scheduler.add_job(run_digest, CronTrigger(hour=21, minute=0, timezone="Europe/Paris"), id="daily-vinted-roundup", replace_existing=True, max_instances=1, coalesce=True)
    scheduler.start()
    app.logger.info("Daily roundup scheduled for 21:00 Europe/Paris")
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")), threads=4)


if __name__ == "__main__":
    main()
