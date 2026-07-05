import { fetchOHLCV, computeIndicators, generateSignals } from '../../_lib/scanner.js';

export async function onRequest(context) {
  const { symbol } = context.params;
  const env = context.env || {};
  const exchange = env.EXCHANGE || 'bybit';
  const timeframe = env.TIMEFRAME || '15m';

  try {
    const ohlcv = await fetchOHLCV(exchange, symbol, timeframe);
    if (!ohlcv || ohlcv.length < 50) {
      return new Response(JSON.stringify({ success: false, error: '数据不足' }), {
        headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' },
      });
    }
    const indicators = computeIndicators(ohlcv);
    const signal = generateSignals(ohlcv, indicators);
    const result = {
      symbol,
      timeframe,
      timestamp: new Date().toISOString(),
      last_candle_time: new Date(ohlcv[ohlcv.length - 1][0]).toISOString(),
      ...signal,
    };
    return new Response(JSON.stringify({ success: true, data: result }), {
      headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' },
    });
  } catch (e) {
    return new Response(JSON.stringify({ success: false, error: e.message }), {
      headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' },
    });
  }
}
