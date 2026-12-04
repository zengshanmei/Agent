content = "今天学习了 Python 文件读写。"

with open("output.txt", "w", encoding="utf-8") as file:
    file.write(content)

print("文件保存成功！")