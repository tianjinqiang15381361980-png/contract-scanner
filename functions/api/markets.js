export async function onRequest(context) {
  try {
    const res = await fetch('https://fapi.binance.com/fapi/v1/exchangeInfo');
    if (!res.ok) throw new Error(`Binance error: ${res.status}`);
    const json = await res.json();
    const symbols = json.symbols
      .filter(s => s.symbol.endsWith('USDT'))
      .map(s => s.symbol + '/USDT:USDT')
      .slice(0, 100);
    return new Response(JSON.stringify({ success: true, data: symbols }), {
      headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' },
    });
  } catch (e) {
    return new Response(JSON.stringify({ success: false, error: e.message }), {
      headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' },
    });
  }
}
