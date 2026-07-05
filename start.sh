#!/bin/bash
# 启动合约扫描系统，清除代理直连交易所
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
export no_proxy="*" NO_PROXY="*"
cd /home/qixu/contract-scanner
exec /home/qixu/contract-scanner/venv/bin/python contract_scanner.py
