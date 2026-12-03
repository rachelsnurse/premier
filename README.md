# Premier — Vinted daily roundup

A small private web app for maintaining Vinted searches and emailing the five best matching public listing links every day at **21:00 Europe/Paris** (CET/CEST daylight-saving changes are handled by the timezone scheduler).

## Run it

1. Install Docker and Docker Compose.
2. Copy `.env.example` to `.env` and set `APP_PASSWORD`, a random `FLASK_SECRET_KEY`, your Gmail address, and a Google App Password. Do not use your regular Gmail password. Google App Passwords require 2-Step Verification; create one in your Google Account security settings.
3. Start the app: `docker compose up -d --build`.
4. Open `http://localhost:8080`, sign in with `APP_PASSWORD`, and add/edit your searches.
5. Use **Send a test roundup now** to validate Vinted access and email delivery. Logs: `docker compose logs -f`.

Search settings are saved in the persistent Docker volume. The app container must remain running for the 21:00 schedule. To receive email when away, deploy it to an always-on server or a private container host, and protect the site with HTTPS; do not expose the app directly to the public internet without TLS and additional access controls.

## Search and ranking

Each search supports keywords, optional brand/size/category text filters, a Vinted market URL, and min/max EUR price. Results are filtered, deduplicated and ranked by keyword overlap, then limited to five overall. The email contains short listing descriptions, prices when visible, and direct links.

The Vinted adapter requests unauthenticated public catalog pages only. It checks `robots.txt`, uses a low request rate, stops on access-denied/rate-limit responses, and does not log in, use private APIs, defeat CAPTCHAs, or bypass access controls. Vinted may change its page markup, block automated access, or disallow this use under its terms. If public pages are unavailable, review Vinted's current terms and use an authorized source; don't try to evade restrictions. The test button and container logs help diagnose failures.

## Configuration

- Gmail: create a Google App Password with 2-Step Verification enabled and set it as `SMTP_PASSWORD`.
- `RECIPIENT_EMAIL`: the Gmail inbox that receives the digest.
- `SMTP_USERNAME`: Gmail account used to send it (usually the same inbox).
- `APP_PASSWORD`: password protecting the search editor.
- Schedule: fixed at 21:00 `Europe/Paris`, using local timezone rules.
- Data: persisted in the Docker volume mounted at `/data`.

For a local non-Docker run, install `requirements.txt`, set the environment variables and `DATA_DIR=./data`, then run `python app.py`.
