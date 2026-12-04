tasks = ["学习Python", "了解大模型API"]

while True:
    topic = input("请输入新的学习任务（输入退出结束）：")

    if topic == "退出":
        break

    tasks.append(topic)

print("当前学习任务：")

for i in range(len(tasks)):
    print(str(i+1) +"." + tasks[i])

print("任务总数：" + str(len(tasks)))