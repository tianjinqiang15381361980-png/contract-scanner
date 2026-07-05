# 合约扫描系统

加密货币合约扫描 + 信号生成 + 网页仪表盘

## 架构

```
┌─────────────────────────────────┐
│  浏览器 (HTML 仪表盘)            │  ← http://localhost:8080
│  └ WebSocket / REST             │
├─────────────────────────────────┤
│  contract_scanner.py (FastAPI)  │
│  └ 指标计算 + 信号生成            │
├─────────────────────────────────┤
│  CCXT (交易所 API)               │
│  └ 获取 OHLCV K 线数据           │
├─────────────────────────────────┤
│  交易所 (Binance/OKX/Bybit)      │
└─────────────────────────────────┘
```

## 快速启动

```bash
# 1. 进入项目目录
cd ~/contract-scanner

# 2. 激活环境并启动
source venv/bin/activate
python contract_scanner.py

# 3. 打开浏览器访问
#    http://localhost:8080
#    点击「立即扫描」获取信号
```

## 配置

编辑 `.env` 文件：

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `EXCHANGE` | 交易所名称 | `binance` |
| `SYMBOLS` | 扫描交易对 (逗号分隔) | `BTC/USDT:USDT,ETH/USDT:USDT...` |
| `TIMEFRAME` | K 线周期 | `15m` |
| `PORT` | Web 端口 | `8080` |

## API 接口

| 路径 | 说明 |
|------|------|
| `GET /` | 前端仪表盘 |
| `GET /api/scan` | 扫描所有交易对 |
| `GET /api/scan/{symbol}` | 扫描单个交易对 |
| `GET /api/markets` | 获取可用交易对列表 |
| `WS /ws` | WebSocket 实时推送 |

## 与 Freqtrade 配合

1. 此扫描器负责前端展示和信号预览
2. Freqtrade 在后台运行实际策略和交易
3. 信号可通过 Webhook 或数据库共享

## 信号规则

| 指标 | 买入信号 | 卖出信号 |
|------|----------|----------|
| RSI(14) | `< 30` 超卖 | `> 70` 超买 |
| MACD | 金叉 (上穿信号线) | 死叉 (下穿信号线) |
| 布林带 | 跌破下轨 | 突破上轨 |
| EMA(9/20) | 上穿 | 下穿 |
