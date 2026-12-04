import requests

url = "https://api.github.com/users/octocat/repos"
response = requests.get(url, timeout=10)

print("状态码：", response.status_code)
print("返回类型：", type(response.json()))

#返回列表

data = response.json()
print("数量：", len(data))
print("第一个仓库：", data[0]["name"])