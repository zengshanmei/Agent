import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("LLM_API_KEY")
BASE_URL = os.getenv("LLM_BASE_URL")
MODEL = os.getenv("LLM_MODEL")

if not API_KEY or not BASE_URL or not MODEL:
    #raise是固定关键字作用是主动让程序停下来并报错
    # RuntimeError
    #Python内置的异常类型,意思是"运行时错误"。
    # 这里用它是因为"配置缺失"不属于语法错误、也不属于网络错误，用通用类型最合适。
    raise RuntimeError(
        "配置缺失：请检查项目根目录的 .env 文件，"
        "必须包含 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 三项"
    )

#调用大模型对话一次的函数打包
def call_llm(messages, temperature=0.7, max_tokens=500):
    """
    调用大模型。
    参数 messages: 对话历史列表，每条是 {"role": ..., "content": ...}
    返回: 成功返回回答字符串，失败返回 None
    """
    #请求头
    url = f"{BASE_URL}/chat/completions"#接口地址
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    #请求体
    payload = {
        "model": MODEL,
        "messages": messages,#函数传的参数是历史对话
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    try:
        #请求行
        response = requests.post(url, json=payload, headers=headers, timeout=60)

        if response.status_code == 200:
            data = response.json()
        elif response.status_code == 401:
            print("密钥无效，请检查 .env")
            print("服务器返回：", response.text[:300]) 
            return None
        elif response.status_code == 429:
            print("调用太频繁，被限流了")
            return None
        elif response.status_code >= 500:
            print("服务器故障，不是你的问题")
            return None
        else:
            print("API 调用失败：", response.status_code, response.text[:300])
            return None  # 失败立刻返回，不往下走

        
        return data["choices"][0]["message"]["content"]

    except requests.exceptions.Timeout:
        print("请求超时，稍后重试")
        return None

    except requests.exceptions.ConnectionError:
        print("网络连接失败，请检查网络")
        return None

    except requests.exceptions.RequestException as e:
        print("请求异常：", e)
        return None
    except (KeyError, IndexError) as e:
        print("响应结构异常：", e)
        return None
    # except 只负责"请求没完成"的情况（超时、断网等）
    #requests.exceptions.RequestException是requests库里所有异常的"共同祖先"
    # 捕获它 = 把 requests 能抛出的所有错误一网打尽。除了401 429 500（状态码判断）
    # 401/429/500 是"请求完成了但被拒绝"，走上面的 status_code 分支，不归 except 管
    #requests验证只要网络通了，可以访问服务器就不会出现异常
    #KeyError → 字典里没有"choices"这个键
    #IndexError →choices是空列表,[0]取不到