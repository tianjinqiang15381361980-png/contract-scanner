#!/bin/bash
# 在干净的环境中启动合约扫描器
cd /home/qixu/contract-scanner
exec env -i HOME="$HOME" PATH="$PATH" no_proxy="*" NO_PROXY="*" \
    /home/qixu/contract-scanner/venv/bin/python contract_scanner.py
