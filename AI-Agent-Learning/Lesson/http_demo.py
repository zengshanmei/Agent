import requests
#发请求 → 看状态码 → 解析 JSON → 取字段 → 异常处理

url = "https://api.github.com/users/octocat/abc123"
#url = "https://api.github.com/users/octocat"

response = requests.get(url, timeout=10)

print("状态码：", response.status_code)

if response.status_code == 200:
    data = response.json()
    print("用户名：", data["login"])
    print("公开仓库数：", data["public_repos"])
    print("粉丝数：", data["followers"])
else:
    print("请求失败，状态码：", response.status_code)