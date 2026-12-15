import json
import os
import time
from curl_cffi import requests 

TOKEN = "9109497380:AAEG7lrDkGsepwx_OYuTCUvd3EV-XDdT3DU"
CHAT_ID = "6684067963"

DISCOUNT_PERCENT = 0.01  # Тестовая скидка 1% (после проверки поменяем на 0.25)
MIN_PROFIT_BYN = 1       # Тестовая выгода 1 BYN (после проверки поменяем на 100)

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
    memory = ""
    for p in params:
        if p.get("p") == "mobile_phones_model":
            model = str(p.get("vl", "")).lower()
        if p.get("p") == "mobile_phones_memory":
            memory = str(p.get("vl", "")).lower()

    if not model or "iphone" not in model:
        return None

    old_models = ["iphone 4", "iphone 5", "iphone 6", "iphone 7", "iphone 8", "iphone se"]
    if any(old in model for old in old_models):
        return None

    return f"{model} {memory}".strip()

def get_description(ad_id):
    try:
        api_host = "api." + "kufar.by"
        url = f"https://{api_host}/search-api/v2/item/{ad_id}/rendered"
        resp = requests.get(url, impersonate="chrome", timeout=10)
        if resp.status_code == 200 and resp.text.strip().startswith("{"):
            data = resp.json()
            return data.get("result", {}).get("body", "")
    except Exception:
        pass
    return ""

def send_telegram(text):
    tg_host = "api." + "telegram.org"
    url = f"https://{tg_host}/bot{TOKEN}/sendMessage"
    resp = requests.post(url, json={
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML"
    }, timeout=10)
    print("Ответ Telegram:", resp.status_code, resp.text)

def main():
    send_telegram("Тест связи: радар запущен!")
    seen_ids = load_seen()
    api_host = "api." + "kufar.by"
    url = f"https://{api_host}/search-api/v2/search/rendered-paginated?cat=17010&cur=BYN&lang=ru&query=iphone&size=200&sort=lst.d"

    resp = requests.get(url, impersonate="chrome", timeout=15)
    print("Статус Куфара:", resp.status_code)

    if resp.status_code != 200 or not resp.text.strip().startswith("{"):
        print("Куфар не отдал JSON. Начало ответа:", resp.text[:200])
        return

    ads = resp.json().get("ads", [])
    print("Найдено объявлений:", len(ads))

    market_prices = {}
    valid_ads = []

    for ad in ads:
        price = float(ad.get("price_byn", 0)) / 100
        if price < 150:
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
    stop_words = ["куплю", "скупка", "чехол", "коробк", "на запчасти", "на разбор", "заблокирован"]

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

        if discount >= DISCOUNT_PERCENT and diff >= MIN_PROFIT_BYN:
            title = ad.get("subject") or item["key"].upper()
            if any(word in title.lower() for word in stop_words):
                continue

            site_host = "www." + "kufar.by"
            link = ad.get("ad_link") or f"https://{site_host}/item/{ad_id}"
            desc = get_description(ad_id)
            short_desc = desc[:300] + "..." if len(desc) > 300 else desc

            msg = (
                f"🔥 <b>{title}</b>\n"
                f"💰 Цена: <b>{round(item['price'])} BYN</b> (Рынок: ~{round(avg_price)} BYN | Выгода: <b>{round(diff)} BYN</b>)\n"
                f"📝 <i>{short_desc or 'Без описания'}</i>\n"
                f"🔗 <a href='{link}'>Открыть на Куфаре</a>"
            )
            send_telegram(msg)
            time.sleep(1)

    save_seen(new_seen)

if __name__ == "__main__":
    main()
