"""
contract_scanner.py — 加密货币合约扫描系统后端

架构:
  CCXT (交易所数据) → 指标计算 → 信号生成 → FastAPI → 前端仪表盘

配合 Freqtrade 使用: 可将此 API 信号与 Freqtrade 策略对接。
"""

import os
import asyncio
import concurrent.futures
from datetime import datetime, timezone

# 清除代理环境变量 (让 requests 走指定的 PROXY)
for k in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"]:
    os.environ.pop(k, None)

import pandas as pd
import requests  # 直接 HTTP 请求, 避免 CCXT load_markets 超时
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

load_dotenv()

# ── 配置 ──────────────────────────────────────────────────────────────
EXCHANGE_NAME = os.getenv("EXCHANGE", "okx")
SYMBOLS = [s.strip() for s in os.getenv("SYMBOLS", "BTC/USDT:USDT,ETH/USDT:USDT,SOL/USDT:USDT").split(",")]
TIMEFRAME = os.getenv("TIMEFRAME", "15m")
LIMIT = 100  # K 线数量
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8081"))
MAX_WORKERS = 5

# WARP 代理 (用于访问海外交易所 API)
PROXY = os.getenv("PROXY", "http://127.0.0.1:21001")

# ── 交易所 (直接 HTTP) ──────────────────────────────────────────────
# 交易所 API 端点
EXCHANGE_API = {
    "binance": {
        "futures": "https://fapi.binance.com",
        "spot": "https://api.binance.com",
    },
    "okx": {
        "swap": "https://www.okx.com",
    },
    "bybit": {
        "linear": "https://api.bybit.com",
    },
}

_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": "Mozilla/5.0"})
_SESSION.trust_env = False  # 不走系统代理变量
# 使用系统代理 10808 访问海外交易所
_SESSION.proxies = {"http": "http://127.0.0.1:10808", "https": "http://127.0.0.1:10808"}


def fetch_ohlcv(symbol: str, exchange_name: str = None, timeframe: str = None, limit: int = None) -> list:
    """直接 HTTP 请求获取 K 线数据，不依赖 CCXT"""
    ex = exchange_name or EXCHANGE_NAME
    tf = timeframe or TIMEFRAME
    lm = limit or LIMIT

    if ex == "binance":
        # Binance 合约 (fapi)
        base = EXCHANGE_API["binance"]["futures"]
        interval_map = {
            "1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m",
            "1h": "1h", "4h": "4h", "1d": "1d",
        }
        params = {
            "symbol": symbol.replace("/", "").replace(":USDT", ""),
            "interval": interval_map.get(tf, "15m"),
            "limit": lm,
        }
        resp = _SESSION.get(f"{base}/fapi/v1/klines", params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        # Binance 返回: [time, open, high, low, close, volume, ...]
        return [[
            int(d[0]),
            float(d[1]), float(d[2]), float(d[3]), float(d[4]), float(d[5]),
        ] for d in data]

    elif ex == "okx":
        base = EXCHANGE_API["okx"]["swap"]
        # OKX 交易对格式: BTC-USDT-SWAP
        okx_symbol = symbol.replace("/", "-").replace(":USDT", "-SWAP")
        interval_map = {
            "1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m",
            "1h": "1H", "4h": "4H", "1d": "1D",
        }
        params = {
            "instId": okx_symbol,
            "bar": interval_map.get(tf, "15m"),
            "limit": str(lm),
        }
        resp = _SESSION.get(f"{base}/api/v5/market/candles", params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != "0":
            raise Exception(f"OKX error: {data}")
        # OKX 返回: [ts, o, h, l, c, vol, volCcy, volCcyQuote]
        return [[
            int(d[0]),
            float(d[1]), float(d[2]), float(d[3]), float(d[4]), float(d[5]),
        ] for d in data["data"]]

    elif ex == "bybit":
        base = EXCHANGE_API["bybit"]["linear"]
        # Bybit 交易对格式: BTCUSDT
        bybit_symbol = symbol.replace("/", "").replace(":USDT", "USDT")
        interval_map = {
            "1m": "1", "5m": "5", "15m": "15", "30m": "30",
            "1h": "60", "4h": "240", "1d": "D",
        }
        params = {
            "category": "linear",
            "symbol": bybit_symbol,
            "interval": interval_map.get(tf, "15"),
            "limit": lm,
        }
        resp = _SESSION.get(f"{base}/v5/market/kline", params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        if data.get("retCode") != 0:
            raise Exception(f"Bybit error: {data}")
        # Bybit 返回: [ts, o, h, l, c, vol, turnover]
        return [[
            int(d[0]),
            float(d[1]), float(d[2]), float(d[3]), float(d[4]), float(d[5]),
        ] for d in data["result"]["list"]]

    else:
        raise Exception(f"不支持的交易所: {ex}")


def fetch_single_sync(symbol: str) -> dict:
    """获取单个交易对数据"""
    try:
        ohlcv = fetch_ohlcv(symbol)
        if not ohlcv:
            return {"symbol": symbol, "error": "无数据"}

        df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df = compute_indicators(df)
        signal = generate_signals(df)

        return {
            "symbol": symbol,
            "timeframe": TIMEFRAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "last_candle_time": datetime.fromtimestamp(ohlcv[-1][0] / 1000, tz=timezone.utc).isoformat(),
            **signal,
        }
    except Exception as e:
        return {"symbol": symbol, "error": str(e)}

# ── 技术指标 ──────────────────────────────────────────────────────────
def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """计算技术指标并生成交易信号"""

    # --- RSI ---
    delta = df["close"].diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta.where(delta < 0, 0.0))
    avg_gain = gain.rolling(window=14).mean()
    avg_loss = loss.rolling(window=14).mean()
    rs = avg_gain / avg_loss
    df["rsi"] = 100 - (100 / (1 + rs))

    # --- EMA ---
    df["ema9"] = df["close"].ewm(span=9, adjust=False).mean()
    df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()

    # --- MACD ---
    ema12 = df["close"].ewm(span=12, adjust=False).mean()
    ema26 = df["close"].ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    # --- 布林带 ---
    bb_sma = df["close"].rolling(window=20).mean()
    bb_std = df["close"].rolling(window=20).std()
    df["bb_upper"] = bb_sma + 2 * bb_std
    df["bb_lower"] = bb_sma - 2 * bb_std
    df["bb_mid"] = bb_sma

    # --- 成交量指标 ---
    df["volume_sma"] = df["volume"].rolling(window=20).mean()
    df["volume_ratio"] = df["volume"] / df["volume_sma"]

    return df


def generate_signals(df: pd.DataFrame) -> dict:
    """根据指标生成买卖信号"""
    last = df.iloc[-1]
    prev = df.iloc[-2]

    signals = []
    signal_strength = 0  # 正=多头, 负=空头

    # 1. RSI 超买超卖
    if last["rsi"] < 30:
        signals.append({"type": "buy", "indicator": "RSI", "value": f"{last['rsi']:.1f}", "detail": "超卖"})
        signal_strength += 2
    elif last["rsi"] > 70:
        signals.append({"type": "sell", "indicator": "RSI", "value": f"{last['rsi']:.1f}", "detail": "超买"})
        signal_strength -= 2

    # 2. MACD 金叉/死叉
    if prev["macd"] <= prev["macd_signal"] and last["macd"] > last["macd_signal"]:
        signals.append({"type": "buy", "indicator": "MACD", "value": f"{last['macd']:.2f}", "detail": "金叉"})
        signal_strength += 2
    elif prev["macd"] >= prev["macd_signal"] and last["macd"] < last["macd_signal"]:
        signals.append({"type": "sell", "indicator": "MACD", "value": f"{last['macd']:.2f}", "detail": "死叉"})
        signal_strength -= 2

    # 3. 布林带突破
    if last["close"] < last["bb_lower"]:
        signals.append({"type": "buy", "indicator": "BB", "value": f"{last['close']:.2f}", "detail": "跌破下轨"})
        signal_strength += 1
    elif last["close"] > last["bb_upper"]:
        signals.append({"type": "sell", "indicator": "BB", "value": f"{last['close']:.2f}", "detail": "突破上轨"})
        signal_strength -= 1

    # 4. EMA 交叉
    if prev["ema9"] <= prev["ema20"] and last["ema9"] > last["ema20"]:
        signals.append({"type": "buy", "indicator": "EMA", "value": f"{last['ema9']:.2f}", "detail": "EMA9 上穿 EMA20"})
        signal_strength += 1
    elif prev["ema9"] >= prev["ema20"] and last["ema9"] < last["ema20"]:
        signals.append({"type": "sell", "indicator": "EMA", "value": f"{last['ema9']:.2f}", "detail": "EMA9 下穿 EMA20"})
        signal_strength -= 1

    # 综合判断
    if signal_strength >= 2:
        verdict = "buy"
    elif signal_strength <= -2:
        verdict = "sell"
    else:
        verdict = "neutral"

    return {
        "verdict": verdict,
        "strength": signal_strength,
        "signals": signals,
        "indicators": {
            "rsi": round(last["rsi"], 1),
            "macd": round(last["macd"], 2),
            "macd_signal": round(last["macd_signal"], 2),
            "macd_hist": round(last["macd_hist"], 4),
            "bb_upper": round(last["bb_upper"], 2),
            "bb_lower": round(last["bb_lower"], 2),
            "bb_mid": round(last["bb_mid"], 2),
            "ema9": round(last["ema9"], 2),
            "ema20": round(last["ema20"], 2),
            "ema50": round(last["ema50"], 2),
            "volume_ratio": round(last["volume_ratio"], 2),
        },
        "price": {
            "open": round(last["open"], 2),
            "high": round(last["high"], 2),
            "low": round(last["low"], 2),
            "close": round(last["close"], 2),
            "volume": round(last["volume"], 2),
            "change_24h": round(((last["close"] - last["open"]) / last["open"]) * 100, 2),
        },
    }


# ── FastAPI App ──────────────────────────────────────────────────────
app = FastAPI(title="合约扫描系统", version="1.0.0")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 静态文件
static_dir = os.path.join(BASE_DIR, "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# 线程池 (避免同步 CCXT 阻塞事件循环)
_thread_pool = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)


@app.get("/api/scan", summary="扫描所有交易对")
async def api_scan():
    """扫描并返回所有交易对的指标和信号"""
    loop = asyncio.get_event_loop()
    tasks = [loop.run_in_executor(_thread_pool, fetch_single_sync, sym) for sym in SYMBOLS]
    results = await asyncio.gather(*tasks)
    # 按信号强度排序
    results.sort(key=lambda x: abs(x.get("strength", 0)) if "strength" in x else 0, reverse=True)
    return {"success": True, "data": results, "count": len(results)}


@app.get("/api/scan/{symbol}", summary="扫描单个交易对")
async def api_scan_symbol(symbol: str):
    """获取单个交易对的详细指标"""
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(_thread_pool, fetch_single_sync, symbol)
    if "error" in result:
        return {"success": False, "error": result["error"]}
    return {"success": True, "data": result}


@app.get("/api/markets", summary="获取可用交易对")
async def api_markets():
    """获取交易所可用交易对"""
    # Binance 合约交易对列表 (直接请求)
    try:
        resp = _SESSION.get(f"{EXCHANGE_API['binance']['futures']}/fapi/v1/exchangeInfo", timeout=15)
        resp.raise_for_status()
        data = resp.json()
        symbols = [s["symbol"] + "/USDT:USDT" for s in data.get("symbols", []) if s["symbol"].endswith("USDT")]
        return {"success": True, "data": symbols[:100]}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.get("/", response_class=HTMLResponse)
async def index():
    """前端仪表盘"""
    with open(os.path.join(BASE_DIR, "templates", "index.html"), encoding="utf-8") as f:
        return f.read()


# ── WebSocket 实时推送 ──────────────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        dead = []
        for conn in self.active_connections:
            try:
                await conn.send_json(message)
            except Exception:
                dead.append(conn)
        for d in dead:
            self.active_connections.remove(d)


manager = ConnectionManager()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "scan":
                loop = asyncio.get_event_loop()
                tasks = [loop.run_in_executor(_thread_pool, fetch_single_sync, sym) for sym in SYMBOLS]
                results = await asyncio.gather(*tasks)
                results.sort(key=lambda x: abs(x.get("strength", 0)) if "strength" in x else 0, reverse=True)
                await manager.broadcast({
                    "type": "scan_result",
                    "data": results,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# ── 启动 ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    print(f"🚀 合约扫描系统启动 — http://{HOST}:{PORT}")
    print(f"📊 交易对 ({len(SYMBOLS)}): {', '.join(SYMBOLS)}")
    print(f"⏱  周期: {TIMEFRAME}")
    print(f"💡 打开浏览器访问 http://localhost:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
