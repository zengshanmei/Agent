"""模型调用层：requests + OpenAI 兼容 chat/completions 接口。"""

import logging

import requests

from config import API_KEY, BASE_URL, MODEL, REQUEST_TIMEOUT, validate

logger = logging.getLogger("after_sales.llm")

# 导入时自检配置，缺失直接给出中文提示。
validate()


def _post(messages: list[dict], payload_extra: dict) -> dict | None:
    """发送一次 chat/completions 请求，成功返回完整响应 JSON，失败返回 None。"""
    url = f"{BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {"model": MODEL, "messages": messages, **payload_extra}

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=REQUEST_TIMEOUT)

        if response.status_code == 200:
            return response.json()
        if response.status_code == 401:
            logger.error("密钥无效，请检查 .env")
            return None
        if response.status_code == 429:
            logger.warning("调用太频繁，被限流了")
            return None
        if response.status_code >= 500:
            logger.error("模型服务故障：%s", response.status_code)
            return None

        logger.error("API 调用失败：%s %s", response.status_code, response.text[:300])
        return None

    except requests.exceptions.Timeout:
        logger.error("请求超时")
        return None
    except requests.exceptions.ConnectionError:
        logger.error("网络连接失败，请检查网络")
        return None
    except requests.exceptions.RequestException as exc:
        logger.error("请求异常：%s", exc)
        return None
    except ValueError as exc:
        logger.error("响应不是合法 JSON：%s", exc)
        return None


def call_llm_raw(
    messages: list[dict],
    tools: list[dict] | None = None,
    temperature: float = 0.2,
    max_tokens: int = 800,
) -> dict | None:
    """调用模型并返回原始 message（可能含 tool_calls）；失败返回 None。"""
    extra = {"temperature": temperature, "max_tokens": max_tokens}
    if tools:
        extra["tools"] = tools
        extra["tool_choice"] = "auto"

    data = _post(messages, extra)
    if data is None:
        return None

    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError) as exc:
        logger.error("响应结构异常：%s", exc)
        return None

    if not isinstance(message, dict):
        logger.error("响应结构异常：message 不是对象")
        return None
    return message
