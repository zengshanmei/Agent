import requests

url = "https://httpbin.org/post"

payload = {
    "order_id": "1001",
    "action": "check_logistics"
    
}

headers = {
    "Authorization": "Bearer my-test-key"
}

try:

    response = requests.post(url, json=payload, headers=headers, timeout=10)

    print("状态码：", response.status_code)

    if response.status_code == 200:

        data = response.json()

        print("\n服务器收到的 JSON 数据：", data["json"])
        print("服务器收到的 Authorization 头：", data["headers"].get("Authorization"))
        print("服务器收到的 Content-Type：", data["headers"].get("Content-Type"))
    else:
        print("请求失败，状态码：", response.status_code)

except requests.exceptions.RequestException as e:
    print("请求失败：",e)

