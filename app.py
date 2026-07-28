import os
import logging
import requests
from flask import Flask, request, jsonify

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("webhook")

app = Flask(__name__)

ALPACA_KEY_ID = os.environ["ALPACA_KEY_ID"]
ALPACA_SECRET_KEY = os.environ["ALPACA_SECRET_KEY"]
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
TRADE_NOTIONAL = float(os.environ.get("TRADE_NOTIONAL", "650"))  # dollars per position, ~95% of $700

ALPACA_BASE = "https://paper-api.alpaca.markets"
HEADERS = {
    "APCA-API-KEY-ID": ALPACA_KEY_ID,
    "APCA-API-SECRET-KEY": ALPACA_SECRET_KEY,
    "Content-Type": "application/json",
}


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/webhook", methods=["POST"])
def webhook():
    payload = request.get_json(force=True, silent=True) or {}

    if payload.get("secret") != WEBHOOK_SECRET:
        log.warning("Rejected webhook: bad or missing secret")
        return jsonify({"error": "unauthorized"}), 401

    action = payload.get("action")
    symbol = payload.get("symbol", "").upper().lstrip(":")
    # TradingView {{ticker}} sometimes includes exchange prefix like "AMEX:IWM" -> strip it
    if ":" in symbol:
        symbol = symbol.split(":")[-1]

    if not action or not symbol:
        return jsonify({"error": "missing action or symbol"}), 400

    log.info(f"Webhook received: action={action} symbol={symbol}")

    try:
        if action == "buy":
            result = place_buy(symbol)
        elif action == "sell":
            result = close_position(symbol)
        else:
            return jsonify({"error": f"unknown action {action}"}), 400
    except requests.HTTPError as e:
        log.error(f"Alpaca error: {e.response.text}")
        return jsonify({"error": "alpaca_error", "detail": e.response.text}), 502

    return jsonify({"status": "submitted", "result": result})


def place_buy(symbol):
    order = {
        "symbol": symbol,
        "notional": str(TRADE_NOTIONAL),
        "side": "buy",
        "type": "market",
        "time_in_force": "day",
    }
    r = requests.post(f"{ALPACA_BASE}/v2/orders", headers=HEADERS, json=order, timeout=15)
    r.raise_for_status()
    return r.json()


def close_position(symbol):
    r = requests.delete(f"{ALPACA_BASE}/v2/positions/{symbol}", headers=HEADERS, timeout=15)
    if r.status_code == 404:
        log.info(f"No open position for {symbol}, nothing to close")
        return {"detail": "no open position"}
    r.raise_for_status()
    return r.json()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
