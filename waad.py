import os
import time
import threading
import requests
import pandas as pd
import ta
from flask import Flask
from dotenv import load_dotenv  # NEW — to load .env locally

# === Load environment variables from .env (for local use) ===
load_dotenv()

# === Load secrets (from Replit Secrets or .env) ===
CMC_API_KEY = os.getenv("CMC_API_KEY")
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

# === Check if variables loaded correctly ===
if not CMC_API_KEY:
    print("❌ CoinMarketCap API key not found. Please set CMC_API_KEY in Replit Secrets or .env file.")
if not BOT_TOKEN:
    print("❌ Telegram Bot Token not found. Please set BOT_TOKEN in Replit Secrets or .env file.")
if not CHAT_ID:
    print("❌ Telegram Chat ID not found. Please set CHAT_ID in Replit Secrets or .env file.")

try:
    CHAT_ID = int(CHAT_ID)
except Exception:
    pass  # keep as string if it's a channel username

# === Get Top 15 Coins from CoinMarketCap ===
def get_top_15_symbols():
    url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"
    headers = {"Accepts": "application/json", "X-CMC_PRO_API_KEY": CMC_API_KEY}
    params = {"start": "1", "limit": "25", "convert": "USD"}

    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if "data" not in data:
            print("❌ خطأ: لا يوجد 'data' في استجابة CMC:", data)
            return []
        return [coin["symbol"] for coin in data["data"]]
    except Exception as e:
        print("⚠️ خطأ في جلب الرموز من CMC:", e)
        return []

# === Check if symbol exists on Binance ===
def is_symbol_valid_on_binance(symbol):
    symbol_pair = symbol + "USDT"
    url = f"https://api.binance.com/api/v3/exchangeInfo?symbol={symbol_pair}"
    r = requests.get(url, timeout=10)
    return r.status_code == 200

# === Get Klines (Candlestick data) ===
def get_klines(symbol, interval="15m", limit=50):
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol + "USDT", "interval": interval, "limit": limit}
    r = requests.get(url, params=params, timeout=15)
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, list):
        raise ValueError(f"بيانات غير متوقعة من Binance لـ {symbol}: {data}")
    return data

# === Bollinger Band Check ===
def check_bollinger_break(data):
    if not data or len(data) < 20:
        return False
    df = pd.DataFrame(
        data,
        columns=[
            "timestamp", "open", "high", "low", "close", "volume",
            "_1", "_2", "_3", "_4", "_5", "_6"
        ]
    )
    df["close"] = df["close"].astype(float)
    if len(df["close"]) < 20:
        return False

    df["bb_bbm"] = ta.volatility.bollinger_mavg(df["close"], window=20)
    df["bb_bbh"] = ta.volatility.bollinger_hband(df["close"], window=20)
    df["bb_bbl"] = ta.volatility.bollinger_lband(df["close"], window=20)
    df.dropna(inplace=True)
    if df.empty:
        return False

    last_close = df["close"].iloc[-1]
    last_lower_band = df["bb_bbl"].iloc[-1]
    return last_close < last_lower_band

# === Send Telegram Message ===
def send_telegram_message(bot_token, chat_id, message):
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message}
    try:
        r = requests.post(url, data=payload, timeout=10)
        r.raise_for_status()
        print(f"📩 تم إرسال إشعار: {message}")
    except Exception as e:
        print("⚠️ خطأ عند إرسال رسالة تلغرام:", e)

# === Main Loop ===
def run_check_loop():
    while True:
        try:
            print("🔄 بدء دورة جديدة...")
            symbols = get_top_15_symbols()
            if not symbols:
                print("⚠️ لم يتم الحصول على رموز العملات.")
            else:
                valid_symbols = []
                for s in symbols:
                    try:
                        if is_symbol_valid_on_binance(s):
                            valid_symbols.append(s)
                        else:
                            print(f"🚫 غير متاح على Binance: {s}")
                    except Exception as e:
                        print(f"⚠️ خطأ عند التحقق من {s}: {e}")

                for symbol in valid_symbols:
                    try:
                        data = get_klines(symbol)
                        if check_bollinger_break(data):
                            message = f"🔻 {symbol} أغلق تحت الخط السفلي للبولينجر باند على فاصل 15 دقيقة."
                            send_telegram_message(BOT_TOKEN, CHAT_ID, message)
                    except Exception as e:
                        print(f"⚠️ خطأ مع {symbol}: {e}")
        except Exception as e:
            print("⚠️ خطأ عام في الدورة:", e)

        print("🕒 انتظار 15 دقيقة للدورة التالية...")
        time.sleep(900)  # 15 minutes

# === Flask Server (for Replit keep-alive) ===
app = Flask(__name__)

@app.route("/")
def home():
    return "✅ Bot is running and monitoring coins."

def start_background_thread():
    t = threading.Thread(target=run_check_loop, daemon=True)
    t.start()

if __name__ == "__main__":
    start_background_thread()
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
