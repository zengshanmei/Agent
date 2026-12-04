content = input("请输入今天的学习内容：")

with open("study_notes.txt", "a", encoding="utf-8") as file:
    file.write(content + "\n")

with open("study_notes.txt", "r", encoding="utf-8") as file:
    saved_content = file.read()

print("当前全部学习笔记：")
print(saved_content)