#!/bin/bash
# Mac：雙擊打開 Yeep Hub（要有 Python 3.9 以上；不裝任何套件）
cd "$(dirname "$0")"
exec python3 YeepHub.pyw "$@"
