# -*- coding: utf-8 -*-
"""服务启动引导：把仓库根目录放进 sys.path，避免依赖当前工作目录。"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
