import logging
import re
import time
from urllib.parse import quote_plus, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)
USER_AGENT = "PremierVintedRoundup/1.0 (personal daily listing links; no login)"
PRICE_RE = re.compile(r"(?:€\s?\d[\d.,]*|\d[\d.,]*\s?€)")


def can_fetch(session, base_url, target_url):
    robots_url = urljoin(base_url, "/robots.txt")
    parser = RobotFileParser()
    parser.set_url(robots_url)
    try:
        response = session.get(robots_url, timeout=15)
        if response.status_code >= 400:
            return False
        parser.parse(response.text.splitlines())
        return parser.can_fetch(USER_AGENT, target_url)
    except requests.RequestException:
        log.warning("Could not check robots.txt for %s; skipping market", base_url)
        return False


def search_url(search):
    base = search.get("market_url", "https://www.vinted.fr").rstrip("/")
    # Vinted's public catalog URL; only fetch it as an unauthenticated public page.
    return f"{base}/catalog?search_text={quote_plus(search['keywords'])}"


def extract_listings(html, page_url, search):
    soup = BeautifulSoup(html, "html.parser")
    found = {}
    for link in soup.select('a[href*="/items/"]'):
        href = urljoin(page_url, link.get("href", ""))
        parsed = urlparse(href)
        if parsed.scheme != "https" or not parsed.hostname or not parsed.hostname.endswith("vinted.") and "vinted." not in parsed.hostname:
            continue
        # Pick the closest meaningful card container, avoiding the entire page.
        node = link
        for _ in range(6):
            parent = node.parent
            if parent is None or parent.name in ("body", "html"):
                break
            node = parent
            text = " ".join(node.stripped_strings)
            if PRICE_RE.search(text) and len(text) < 1200:
                break
        title = link.get("title") or " ".join(link.stripped_strings) or link.get("aria-label") or "Vinted listing"
        card_text = " ".join(node.stripped_strings)
        if len(title) < 4 and card_text:
            title = card_text[:180]
        price_match = PRICE_RE.search(card_text)
        price_text = price_match.group(0) if price_match else "Price not listed"
        price = None
        if price_match:
            raw = price_match.group(0).replace("€", "").replace(" ", "").replace(".", "").replace(",", ".")
            try:
                price = float(raw)
            except ValueError:
                pass
        result = {"url": href, "title": title[:180], "price_text": price_text, "price": price, "search": search["keywords"], "score": 0}
        key = href.split("?", 1)[0]
        if key not in found:
            found[key] = result
    return list(found.values())


def score_item(item, search):
    title = item["title"].casefold()
    card = (item["title"] + " " + item.get("price_text", "")).casefold()
    keywords = search.get("keywords", "").casefold().split()
    brand = search.get("brand", "").casefold().strip()
    size = search.get("size", "").casefold().strip()
    category = search.get("category", "").casefold().strip()
    if brand and brand not in card:
        return None
    if size and size not in card:
        return None
    if category and category not in card:
        return None
    if item.get("price") is not None:
        if search.get("min_price") is not None and item["price"] < float(search["min_price"]):
            return None
        if search.get("max_price") is not None and item["price"] > float(search["max_price"]):
            return None
    elif search.get("min_price") is not None or search.get("max_price") is not None:
        return None
    item["score"] = sum(1 for word in keywords if word in title) + (2 if brand else 0) + (1 if size else 0)
    return item


def find_matches(searches):
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    gathered = {}
    for search in searches:
        url = search_url(search)
        base = search.get("market_url", "https://www.vinted.fr").rstrip("/")
        if not can_fetch(session, base, url):
            log.warning("Skipping search because robots.txt disallows it or is unavailable: %s", url)
            continue
        try:
            response = session.get(url, timeout=25)
            if response.status_code in (401, 403, 429):
                log.warning("Vinted returned %s for %s; stopping requests", response.status_code, url)
                break
            response.raise_for_status()
            for item in extract_listings(response.text, response.url, search):
                matched = score_item(item, search)
                if matched:
                    key = matched["url"].split("?", 1)[0]
                    if key not in gathered or matched["score"] > gathered[key]["score"]:
                        gathered[key] = matched
        except requests.RequestException:
            log.exception("Could not fetch Vinted search: %s", url)
        time.sleep(2)
    return sorted(gathered.values(), key=lambda item: (-item["score"], item["price"] is None, item["price"] or 0))[:5]
