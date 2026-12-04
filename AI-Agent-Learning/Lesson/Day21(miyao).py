import os
from dotenv import load_dotenv

load_dotenv()#这个函数的工作成果就是往os.environ里写数据

api_key = os.getenv("LLM_API_KEY")#该函数找不到数据时返回None
base_url = os.getenv("LLM_BASE_URL")#os.environ["KEY"]找不到数据时抛KeyError,程序崩溃

#repr()会把字符串的 真实内容 原样带引号打印出来，检查网址是否输入正确
if not base_url.startswith("https://"):
    print("警告：LLM_BASE_URL 格式异常：", repr(base_url))

if not api_key:
    print("未找到 LLM_API_KEY，请检查项目根目录的 .env 文件")
else:
    print("密钥已加载，长度：", len(api_key))
    print("密钥前 6 位：", api_key[:6] + "******")
    print("接口地址：", base_url)  
#运行 Day21.py
#     ↓
#load_dotenv() 找 .env → 解析 → 塞进 os.environ
#     ↓
#os.getenv("LLM_API_KEY") 从 os.environ 查
#     ↓
#有值 → 打印长度和前 6 位
#没值 → 提示检查 .env
