import os
import smtplib
from email.message import EmailMessage
from html import escape


def send_digest(items):
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    username = os.environ["SMTP_USERNAME"]
    password = os.environ["SMTP_PASSWORD"]
    recipient = os.environ["RECIPIENT_EMAIL"]
    sender = os.environ.get("SENDER_EMAIL", username)

    msg = EmailMessage()
    msg["Subject"] = f"Your Vinted daily roundup — {len(items)} top match(es)"
    msg["From"] = sender
    msg["To"] = recipient
    if items:
        text = ["Here are today's top Vinted matches:\n"]
        for i, item in enumerate(items, start=1):
            text.append(f"{i}. {item['title']}\n   {item.get('price_text', 'Price not listed')}\n   {item['url']}\n   Search: {item['search']}\n")
        plain = "\n".join(text)
        rows = "".join(
            f'<li><p><a href="{escape(item["url"], quote=True)}">{escape(item["title"])}</a><br>'
            f'{escape(item.get("price_text", "Price not listed"))} · {escape(item["search"])}'</p></li>'
            for item in items
        )
        html = f"<h2>Your top Vinted matches</h2><ol>{rows}</ol><p>Links open the listings on Vinted.</p>"
    else:
        plain = "No matching Vinted listings were found today."
        html = "<p>No matching Vinted listings were found today.</p>"
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=30) as server:
            server.login(username, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.starttls()
            server.login(username, password)
            server.send_message(msg)
