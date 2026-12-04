import os#读取环境变量
import requests#向大模型发出访问请求，并且解析模型返回内容
from dotenv import load_dotenv#读取.env里面的私密内容

load_dotenv()#这个函数的工作成果就是往os.environ里写数据，
             #然后os.getenv从os.environ的字典里面读取内容
API_KEY = os.getenv("LLM_API_KEY")
BASE_URL = os.getenv("LLM_BASE_URL")
MODEL = os.getenv("LLM_MODEL")

url = f"{BASE_URL}/chat/completions"#接口地址，f-string 的好处是
                                    #一眼看出哪里是变量、哪里是固定文字

#请求头
headers = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}
#第一个请求体（里面的内容是第一个问答）
payload = {
    "model": MODEL,
    "messages": [
        {"role": "system", "content": "你是一名专业的电商售后客服，回答简洁礼貌，不超过 50 字。"},
        {"role": "user", "content": "我的订单 999 显示已付款，但一直没发货，怎么回事？"}
    ],
    "temperature": 1.5,
}

try:
    response = requests.post(url, json=payload, headers=headers, timeout=60)
    print("状态码：", response.status_code)

#读取响应过程
    if response.status_code == 200:                      # 200 —— 数字，判断成败
        data = response.json()                           # 响应体，转成 Python 字典
        answer = data["choices"][0]["message"]["content"]#响应体结构
        print("\n模型回答：\n" + answer)
        print("\nToken 用量：", data["usage"])        #usage 是 接口规范规定 的字段
    else:
        print("请求失败：", response.status_code)
        print("错误详情：", response.text[:300])          # 响应体，原始字符串

except requests.exceptions.RequestException as e:
    print("请求异常：", e)