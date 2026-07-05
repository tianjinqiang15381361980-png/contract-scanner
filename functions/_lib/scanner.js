const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36';

const EXCHANGE_API = {
  binance: { futures: 'https://fapi.binance.com' },
  okx: { swap: 'https://www.okx.com' },
  bybit: { linear: 'https://api.bybit.com' },
};

const INTERVAL_MAP = {
  '1m':  { binance: '1m', okx: '1m', bybit: '1' },
  '5m':  { binance: '5m', okx: '5m', bybit: '5' },
  '15m': { binance: '15m', okx: '15m', bybit: '15' },
  '30m': { binance: '30m', okx: '30m', bybit: '30' },
  '1h':  { binance: '1h', okx: '1H', bybit: '60' },
  '4h':  { binance: '4h', okx: '4H', bybit: '240' },
  '1d':  { binance: '1d', okx: '1D', bybit: 'D' },
};

export async function fetchOHLCV(exchange, symbol, timeframe = '15m', limit = 100) {
  const tf = INTERVAL_MAP[timeframe];
  if (!tf) throw new Error(`Unsupported timeframe: ${timeframe}`);

  if (exchange === 'binance') {
    const base = EXCHANGE_API.binance.futures;
    const sym = symbol.replace('/', '').replace(':USDT', '');
    const url = `${base}/fapi/v1/klines?symbol=${sym}&interval=${tf.binance}&limit=${limit}`;
    const res = await fetch(url, { headers: { 'User-Agent': UA } });
    if (!res.ok) throw new Error(`Binance error: ${res.status}`);
    const data = await res.json();
    return data.map(d => [+d[0], +d[1], +d[2], +d[3], +d[4], +d[5]]);
  }

  if (exchange === 'okx') {
    const base = EXCHANGE_API.okx.swap;
    const sym = symbol.replace('/', '-').replace(':USDT', '-SWAP');
    const url = `${base}/api/v5/market/candles?instId=${sym}&bar=${tf.okx}&limit=${limit}`;
    const res = await fetch(url, { headers: { 'User-Agent': UA } });
    if (!res.ok) throw new Error(`OKX error: ${res.status}`);
    const json = await res.json();
    if (json.code !== '0') throw new Error(`OKX error: ${json.code}`);
    return json.data.map(d => [+d[0], +d[1], +d[2], +d[3], +d[4], +d[5]]);
  }

  if (exchange === 'bybit') {
    const base = EXCHANGE_API.bybit.linear;
    const sym = symbol.replace('/', '').replace(':USDT', '');
    const url = `${base}/v5/market/kline?category=linear&symbol=${sym}&interval=${tf.bybit}&limit=${limit}`;
    const res = await fetch(url, { headers: { 'User-Agent': UA } });
    if (!res.ok) throw new Error(`Bybit error: ${res.status}`);
    const json = await res.json();
    if (json.retCode !== 0) throw new Error(`Bybit error: ${json.retCode}`);
    return json.result.list.map(d => [+d[0], +d[1], +d[2], +d[3], +d[4], +d[5]]);
  }

  throw new Error(`Unsupported exchange: ${exchange}`);
}

function calcRSI(closes, period = 14) {
  const gains = [];
  const losses = [];
  for (let i = 1; i < closes.length; i++) {
    const diff = closes[i] - closes[i - 1];
    gains.push(diff > 0 ? diff : 0);
    losses.push(diff < 0 ? -diff : 0);
  }
  const avgGain = [];
  const avgLoss = [];
  for (let i = 0; i < gains.length; i++) {
    if (i === 0) {
      avgGain.push(gains[i]);
      avgLoss.push(losses[i]);
    } else {
      avgGain.push((avgGain[i - 1] * (period - 1) + gains[i]) / period);
      avgLoss.push((avgLoss[i - 1] * (period - 1) + losses[i]) / period);
    }
  }
  const rsi = [];
  for (let i = 0; i < avgGain.length; i++) {
    const rs = avgLoss[i] === 0 ? 100 : avgGain[i] / avgLoss[i];
    rsi.push(100 - 100 / (1 + rs));
  }
  return rsi;
}

function calcEMA(closes, period) {
  const k = 2 / (period + 1);
  const ema = [closes[0]];
  for (let i = 1; i < closes.length; i++) {
    ema.push(closes[i] * k + ema[i - 1] * (1 - k));
  }
  return ema;
}

function calcSMA(closes, period) {
  const sma = [];
  for (let i = 0; i < closes.length; i++) {
    if (i < period - 1) {
      sma.push(closes[i]);
    } else {
      let sum = 0;
      for (let j = i - period + 1; j <= i; j++) sum += closes[j];
      sma.push(sum / period);
    }
  }
  return sma;
}

function calcStd(closes, period) {
  const sma = calcSMA(closes, period);
  const std = [];
  for (let i = 0; i < closes.length; i++) {
    if (i < period - 1) {
      std.push(0);
    } else {
      let sumSq = 0;
      for (let j = i - period + 1; j <= i; j++) sumSq += (closes[j] - sma[i]) ** 2;
      std.push(Math.sqrt(sumSq / period));
    }
  }
  return std;
}

export function computeIndicators(ohlcv) {
  const closes = ohlcv.map(d => d[4]);
  const highs = ohlcv.map(d => d[2]);
  const lows = ohlcv.map(d => d[3]);
  const volumes = ohlcv.map(d => d[5]);

  const rsi = calcRSI(closes);
  const ema9 = calcEMA(closes, 9);
  const ema20 = calcEMA(closes, 20);
  const ema50 = calcEMA(closes, 50);
  const ema12 = calcEMA(closes, 12);
  const ema26 = calcEMA(closes, 26);

  const macd = [];
  const macdSignal = [];
  const macdHist = [];
  for (let i = 0; i < closes.length; i++) {
    macd.push(ema12[i] - ema26[i]);
  }
  const signalEma = calcEMA(macd, 9);
  for (let i = 0; i < macd.length; i++) {
    macdSignal.push(signalEma[i]);
    macdHist.push(macd[i] - signalEma[i]);
  }

  const bbMid = calcSMA(closes, 20);
  const bbStd = calcStd(closes, 20);

  const volSma = calcSMA(volumes, 20);

  return { rsi, ema9, ema20, ema50, macd, macdSignal, macdHist, bbMid, bbStd, volSma };
}

export function generateSignals(ohlcv, indicators) {
  const last = ohlcv.length - 1;
  const prev = ohlcv.length - 2;
  const iLast = indicators.rsi.length - 1;
  const iPrev = indicators.rsi.length - 2;

  const signals = [];
  let strength = 0;

  // RSI
  if (indicators.rsi[iLast] < 30) {
    signals.push({ type: 'buy', indicator: 'RSI', value: indicators.rsi[iLast].toFixed(1), detail: '超卖' });
    strength += 2;
  } else if (indicators.rsi[iLast] > 70) {
    signals.push({ type: 'sell', indicator: 'RSI', value: indicators.rsi[iLast].toFixed(1), detail: '超买' });
    strength -= 2;
  }

  // MACD crossover
  if (indicators.macd[iPrev] <= indicators.macdSignal[iPrev] && indicators.macd[iLast] > indicators.macdSignal[iLast]) {
    signals.push({ type: 'buy', indicator: 'MACD', value: indicators.macd[iLast].toFixed(2), detail: '金叉' });
    strength += 2;
  } else if (indicators.macd[iPrev] >= indicators.macdSignal[iPrev] && indicators.macd[iLast] < indicators.macdSignal[iLast]) {
    signals.push({ type: 'sell', indicator: 'MACD', value: indicators.macd[iLast].toFixed(2), detail: '死叉' });
    strength -= 2;
  }

  // Bollinger Bands
  const bbUpper = indicators.bbMid[iLast] + 2 * indicators.bbStd[iLast];
  const bbLower = indicators.bbMid[iLast] - 2 * indicators.bbStd[iLast];
  if (ohlcv[last][4] < bbLower) {
    signals.push({ type: 'buy', indicator: 'BB', value: ohlcv[last][4].toFixed(2), detail: '跌破下轨' });
    strength += 1;
  } else if (ohlcv[last][4] > bbUpper) {
    signals.push({ type: 'sell', indicator: 'BB', value: ohlcv[last][4].toFixed(2), detail: '突破上轨' });
    strength -= 1;
  }

  // EMA crossover
  if (indicators.ema9[iPrev] <= indicators.ema20[iPrev] && indicators.ema9[iLast] > indicators.ema20[iLast]) {
    signals.push({ type: 'buy', indicator: 'EMA', value: indicators.ema9[iLast].toFixed(2), detail: 'EMA9 上穿 EMA20' });
    strength += 1;
  } else if (indicators.ema9[iPrev] >= indicators.ema20[iPrev] && indicators.ema9[iLast] < indicators.ema20[iLast]) {
    signals.push({ type: 'sell', indicator: 'EMA', value: indicators.ema9[iLast].toFixed(2), detail: 'EMA9 下穿 EMA20' });
    strength -= 1;
  }

  let verdict = 'neutral';
  if (strength >= 2) verdict = 'buy';
  else if (strength <= -2) verdict = 'sell';

  const lastCandle = ohlcv[last];

  return {
    verdict,
    strength,
    signals,
    indicators: {
      rsi: +indicators.rsi[iLast].toFixed(1),
      macd: +indicators.macd[iLast].toFixed(2),
      macd_signal: +indicators.macdSignal[iLast].toFixed(2),
      macd_hist: +indicators.macdHist[iLast].toFixed(4),
      bb_upper: +bbUpper.toFixed(2),
      bb_lower: +bbLower.toFixed(2),
      bb_mid: +indicators.bbMid[iLast].toFixed(2),
      ema9: +indicators.ema9[iLast].toFixed(2),
      ema20: +indicators.ema20[iLast].toFixed(2),
      ema50: +indicators.ema50[iLast].toFixed(2),
      volume_ratio: +(ohlcv[last][5] / indicators.volSma[iLast]).toFixed(2),
    },
    price: {
      open: +lastCandle[1].toFixed(2),
      high: +lastCandle[2].toFixed(2),
      low: +lastCandle[3].toFixed(2),
      close: +lastCandle[4].toFixed(2),
      volume: +lastCandle[5].toFixed(2),
      change_24h: +(((lastCandle[4] - lastCandle[1]) / lastCandle[1]) * 100).toFixed(2),
    },
  };
}
