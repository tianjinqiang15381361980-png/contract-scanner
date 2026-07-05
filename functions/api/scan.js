import { fetchOHLCV, computeIndicators, generateSignals } from '../_lib/scanner.js';

const DEFAULT_SYMBOLS = ['BTC/USDT:USDT', 'ETH/USDT:USDT', 'SOL/USDT:USDT'];
const DEFAULT_EXCHANGE = 'bybit';
const DEFAULT_TIMEFRAME = '15m';

export async function onRequest(context) {
  const env = context.env || {};
  const symbols = (env.SYMBOLS || DEFAULT_SYMBOLS.join(',')).split(',').map(s => s.trim());
  const exchange = env.EXCHANGE || DEFAULT_EXCHANGE;
  const timeframe = env.TIMEFRAME || DEFAULT_TIMEFRAME;

  const results = [];
  for (const symbol of symbols) {
    try {
      const ohlcv = await fetchOHLCV(exchange, symbol, timeframe);
      if (!ohlcv || ohlcv.length < 50) {
        results.push({ symbol, error: '数据不足' });
      } else {
        const indicators = computeIndicators(ohlcv);
        const signal = generateSignals(ohlcv, indicators);
        results.push({
          symbol,
          timeframe,
          timestamp: new Date().toISOString(),
          last_candle_time: new Date(ohlcv[ohlcv.length - 1][0]).toISOString(),
          ...signal,
        });
      }
    } catch (e) {
      results.push({ symbol, error: e.message });
    }
  }

  const data = [...results];
  data.sort((a, b) => Math.abs(b.strength || 0) - Math.abs(a.strength || 0));

  return new Response(JSON.stringify({ success: true, data, count: data.length }), {
    headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' },
  });
}
