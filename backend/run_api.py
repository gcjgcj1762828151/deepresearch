# -*- coding: utf-8 -*-
"""启动 FastAPI 服务（自动加载同目录下的 .env）.

用法:
    python run_api.py
"""
import os

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "agent.app:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "2024")),
        reload=False,
    )
