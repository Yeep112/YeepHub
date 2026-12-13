"""python -m yeephub mcp   AI 連線（MCP 伺服器，給 Claude Desktop / Claude Code 啟動；Yeep Hub 要開著並開啟 AI 連線）
python -m yeephub        跟雙擊 YeepHub.pyw 一樣，打開 Yeep Hub
"""
import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "mcp":
        from .ai.mcp_server import main as _mcp
        sys.exit(_mcp())
    from . import gui
    sys.exit(gui.main(sys.argv[1:]))
