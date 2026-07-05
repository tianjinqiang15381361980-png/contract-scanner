"""测试 CCXT 直连"""
import os
# 清除所有代理
for k in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"]:
    os.environ.pop(k, None)

import asyncio
import ccxt.async_support as ccxt

async def test():
    print(f"Proxy env after cleanup: http_proxy={os.environ.get('http_proxy', '(none)')}")
    
    # Test 1: Binance futures API with correct options
    print("\n=== Binance Futures ===")
    try:
        ex = ccxt.binance({
            "enableRateLimit": True,
            "options": {"defaultType": "future"},
        })
        await ex.load_markets()
        print(f"Markets loaded: {len(ex.markets)} pairs")
        futures = [s for s in ex.symbols if "/USDT:USDT" in s]
        print(f"USDT futures: {len(futures)} pairs")
        if futures:
            print(f"First 3: {futures[:3]}")
            ohlcv = await ex.fetch_ohlcv(futures[0], "15m", limit=3)
            print(f"OHLCV for {futures[0]}: {len(ohlcv)} candles, last: {ohlcv[-1]}")
        await ex.close()
    except Exception as e:
        print(f"Error: {e}")
    
    # Test 2: OKX swap
    print("\n=== OKX Swap ===")
    try:
        ex = ccxt.okx({
            "enableRateLimit": True,
            "options": {"defaultType": "swap"},
        })
        await ex.load_markets()
        swaps = [s for s in ex.symbols if "/USDT" in s and ("SWAP" in s)]
        print(f"USDT swaps: {len(swaps)} pairs")
        if swaps:
            print(f"First 3: {swaps[:3]}")
            ohlcv = await ex.fetch_ohlcv(swaps[0], "15m", limit=3)
            print(f"OHLCV for {swaps[0]}: {len(ohlcv)} candles, last: {ohlcv[-1]}")
        await ex.close()
    except Exception as e:
        print(f"Error: {e}")

asyncio.run(test())
