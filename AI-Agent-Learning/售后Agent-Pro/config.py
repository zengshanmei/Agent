"""配置读取：定位项目根目录 .env，并校验模型配置。"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent
ENV_PATH = PROJECT_DIR.parent / ".env"
load_dotenv(ENV_PATH)

API_KEY = os.getenv("LLM_API_KEY")
BASE_URL = os.getenv("LLM_BASE_URL")
MODEL = os.getenv("LLM_MODEL")

REQUEST_TIMEOUT = 60
HOST = os.getenv("APP_HOST", "127.0.0.1")
PORT = int(os.getenv("APP_PORT", "8000"))

# 后台订单模拟器：每隔多少秒推进一次订单状态。
SIMULATE_INTERVAL = int(os.getenv("SIMULATE_INTERVAL", "20"))


def validate() -> None:
    """三项配置缺一不可，缺失时抛出中文异常（不打印配置值）。"""
    missing = [
        name
        for name, value in (
            ("LLM_API_KEY", API_KEY),
            ("LLM_BASE_URL", BASE_URL),
            ("LLM_MODEL", MODEL),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(
            "配置缺失：请检查 "
            f"{ENV_PATH}，必须包含 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 三项"
        )
