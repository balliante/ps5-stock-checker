import json
import os
import re
import sys
import time
import hashlib
import urllib.request
import urllib.error
import urllib.parse
import subprocess

CONFIG_FILE = os.path.join(os.path.dirname(__file__), "config.json")
STATE_FILE = os.path.join(os.path.dirname(__file__), "last_state.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
    "Accept-Encoding": "identity",
    "Connection": "keep-alive",
    "Cache-Control": "no-cache",
}

BROWSER_RETAILERS = {"Argos", "Currys", "GAME"}


def load_config():
    with open(CONFIG_FILE, "r") as f:
        return json.load(f)


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def fetch_page(url):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        print(f"  [WARN] Failed to fetch {url}: {exc}")
        return None


def fetch_page_browser(url):
    script = """
const {{ chromium }} = require('playwright');
(async () => {{
    const browser = await chromium.launch({{ headless: true }});
    const context = await browser.newContext({{
        userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        locale: 'en-GB',
    }});
    const page = await context.newPage();
    try {{
        await page.goto('{url}', {{ waitUntil: 'domcontentloaded', timeout: 20000 }});
        await page.waitForTimeout(3000);
        const html = await page.content();
        process.stdout.write(html);
    }} catch (e) {{
        process.stderr.write('Browser fetch error: ' + e.message);
        process.exit(1);
    }} finally {{
        await browser.close();
    }}
}})();
""".format(url=url.replace("'", "\\'"))
    try:
        result = subprocess.run(
            ["node", "-e", script],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0 and result.stdout:
            return result.stdout
        print(f"  [WARN] Browser fetch failed for {url}: {result.stderr.strip()}")
        return None
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        print(f"  [WARN] Browser fetch failed for {url}: {exc}")
        return None


def extract_price(html, pattern):
    matches = re.findall(pattern, html)
    prices = []
    for m in matches:
        try:
            prices.append(float(m.replace(",", "")))
        except ValueError:
            continue
    return prices


def check_jsonld_availability(html):
    """Check JSON-LD structured data for product availability."""
    try:
        ld_blocks = re.findall(
            r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            html, re.DOTALL | re.IGNORECASE,
        )
        for block in ld_blocks:
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                continue
            items = [data] if isinstance(data, dict) else data if isinstance(data, list) else []
            for item in items:
                offers = item.get("offers") or item.get("Offers") or []
                if isinstance(offers, dict):
                    offers = [offers]
                for offer in offers:
                    avail = (offer.get("availability") or "").lower()
                    if "instock" in avail or "onlineonly" in avail or "instoreonly" in avail:
                        return True
                    if "outofstock" in avail or "discontinued" in avail or "soldout" in avail:
                        return False
    except Exception:
        pass
    return None


def check_stock(html, in_stock_patterns, out_of_stock_patterns):
    html_lower = html.lower()

    jsonld_result = check_jsonld_availability(html)
    if jsonld_result is not None:
        return jsonld_result

    for pat in out_of_stock_patterns:
        if pat.lower() in html_lower:
            return False

    for pat in in_stock_patterns:
        pat_lower = pat.lower()
        if pat_lower not in html_lower:
            continue
        idx = html_lower.index(pat_lower)
        context_start = max(0, idx - 300)
        context_end = min(len(html_lower), idx + len(pat_lower) + 300)
        context = html_lower[context_start:context_end]
        if "disabled" in context or "aria-disabled" in context or "btn--disabled" in context:
            continue
        if "recommend" in context or "also like" in context or "similar" in context:
            continue
        if "accessori" in context or "bundle" in context:
            continue
        return True

    return False


def send_telegram(bot_token, chat_id, title, message, url=None):
    text = f"{title}\n\n{message}"
    if url:
        text += f"\n\nBuy now: {url}"
    payload = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        data=payload,
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f"  [NOTIFY] Sent Telegram notification: {title}")
            return True
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        print(f"  [ERROR] Failed to send Telegram notification: {exc}")
        return False


def check_retailer(retailer, config, state, bot_token, chat_id):
    name = retailer["name"]
    if not retailer.get("enabled", True):
        print(f"[SKIP] {name} (disabled)")
        return

    print(f"[CHECK] {name}")
    use_browser = name in BROWSER_RETAILERS
    if use_browser:
        print(f"  Using headless browser (anti-bot protected site)")

    price_min = config["price_min"]
    price_max = config["price_max"]

    for url in retailer["urls"]:
        url_key = hashlib.md5(url.encode()).hexdigest()[:12]
        print(f"  Checking: {url}")

        if use_browser:
            html = fetch_page_browser(url)
        else:
            html = fetch_page(url)

        if not html:
            continue

        in_stock = check_stock(
            html,
            retailer["in_stock_patterns"],
            retailer["out_of_stock_patterns"],
        )

        prices = extract_price(html, retailer.get("price_pattern", "£(\\d+\\.?\\d*)"))
        valid_prices = [p for p in prices if price_min <= p <= price_max]

        was_in_stock = state.get(url_key, {}).get("in_stock", False)

        state[url_key] = {
            "retailer": name,
            "url": url,
            "in_stock": in_stock,
            "prices": prices[:5],
            "last_checked": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        }

        if in_stock:
            price_str = ""
            if valid_prices:
                price_str = f" - {min(valid_prices):.2f} GBP"
            elif prices:
                price_str = f" (prices found: {', '.join(f'{p:.2f} GBP' for p in prices[:3])})"

            print(f"  >>> IN STOCK at {name}{price_str}")

            if not was_in_stock:
                if valid_prices or not prices:
                    send_telegram(
                        bot_token,
                        chat_id,
                        f"PS5 IN STOCK at {name}!",
                        f"PS5 available at {name}{price_str}\n\nBuy now before it sells out!",
                        url=url,
                    )
                else:
                    print(f"  [SKIP NOTIFY] Prices outside {price_min}-{price_max} GBP range")
            else:
                print(f"  [INFO] Already notified about this listing")
        else:
            print(f"  Out of stock")

        time.sleep(1)


def main():
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not bot_token or not chat_id:
        print("[ERROR] TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID environment variables must be set")
        sys.exit(1)

    config = load_config()
    state = load_state()

    print(f"PS5 Stock Checker - {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}")
    print(f"Price range: {config['price_min']} - {config['price_max']} GBP")
    print(f"Notifications: Telegram")
    print("-" * 50)

    for retailer in config["retailers"]:
        try:
            check_retailer(retailer, config, state, bot_token, chat_id)
        except Exception as exc:
            print(f"  [ERROR] {retailer['name']}: {exc}")

    save_state(state)
    print("-" * 50)
    print("Check complete.")


if __name__ == "__main__":
    main()
