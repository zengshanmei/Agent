import requests

url = "https://api.github.com/users/octocat"

# 把可能失败的网络操作整段包起来
try:
    response = requests.get(url, timeout=10)
    print("状态码：", response.status_code)

    if response.status_code == 200:
        data = response.json()
        print("用户名：", data["login"])
        print("公开仓库数：", data["public_repos"])
        print("粉丝数：", data["followers"])
        print("创建时间：", data["created_at"])
    else:
        print("请求失败，状态码：", response.status_code)

# 只捕获"网络层失败"，别的错误照常抛出，except 里把异常详情打印出来
except requests.exceptions.RequestException as e:
    print("网络错误，请检查网络连接",e)