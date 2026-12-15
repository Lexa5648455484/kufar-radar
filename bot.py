import json
import os
import time
from curl_cffi import requests

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]

DISCOUNT_PERCENT = 0.45  # Ниже средней цены других продавцов по этой модели минимум на 45%
MIN_PRICE_BYN = 50       # Дороже 50 BYN

SEEN_FILE = "seen_ids.json"

def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_seen(seen_ids):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(seen_ids[-400:], f)

def get_model_key(ad):
    params = ad.get("ad_parameters", [])
    model = ""
    for p in params:
        if p.get("p") == "mobile_phones_model":
            model = str(p.get("vl", "")).lower().strip()
            break

    if not model or "iphone" not in model:
        return None

    allowed_series = ["iphone 11", "iphone 12", "iphone 13", "iphone 14", "iphone 15", "iphone 16", "iphone 17", "iphone 18"]
    if not any(series in model for series in allowed_series):
        return None

    return model

def send_telegram(text):
    tg_host = "api." + "telegram.org"
    url = f"https://{tg_host}/bot{TOKEN}/sendMessage"
    requests.post(url, json={
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML"
    }, timeout=10)

def main():
    seen_ids = load_seen()
    api_host = "api." + "kufar.by"
    url = f"https://{api_host}/search-api/v2/search/rendered-paginated?cat=17010&cur=BYN&lang=ru&query=iphone&size=200&sort=lst.d"

    resp = requests.get(url, impersonate="chrome", timeout=15)
    if resp.status_code != 200 or not resp.text.strip().startswith("{"):
        return

    ads = resp.json().get("ads", [])
    market_prices = {}
    valid_ads = []

    for ad in ads:
        price = float(ad.get("price_byn", 0)) / 100
        if price <= MIN_PRICE_BYN:
            continue
        key = get_model_key(ad)
        if not key:
            continue
        market_prices.setdefault(key, []).append(price)
        valid_ads.append({"ad": ad, "key": key, "price": price})

    medians = {}
    for key, prices in market_prices.items():
        if len(prices) >= 3:
            prices.sort()
            mid = len(prices) // 2
            medians[key] = prices[mid] if len(prices) % 2 != 0 else (prices[mid - 1] + prices[mid]) / 2

    new_seen = list(seen_ids)
    stop_words = ["куплю", "скупка"]

    for item in reversed(valid_ads):
        ad = item["ad"]
        ad_id = str(ad.get("ad_id"))
        if ad_id in seen_ids:
            continue
        new_seen.append(ad_id)

        avg_price = medians.get(item["key"])
        if not avg_price:
            continue

        diff = avg_price - item["price"]
        discount = diff / avg_price

        if discount >= DISCOUNT_PERCENT:
            title = ad.get("subject") or item["key"].upper()
            if any(word in title.lower() for word in stop_words):
                continue

            site_host = "www." + "kufar.by"
            link = ad.get("ad_link") or f"https://{site_host}/item/{ad_id}"

            msg = (
                f"🔥 <b>{title}</b>\n"
                f"📱 Модель: <b>{item['key'].upper()}</b>\n"
                f"💰 Цена: <b>{round(item['price'])} BYN</b> (Рынок по модели: ~{round(avg_price)} BYN)\n"
                f"📉 Скидка: <b>{round(discount * 100)}%</b> (дешевле на <b>{round(diff)} BYN</b>)\n"
                f"🔗 <a href='{link}'>Открыть на Куфаре</a>"
            )
            send_telegram(msg)
            time.sleep(1)

    save_seen(new_seen)

if __name__ == "__main__":
    main()
