def add_task(tasks, topic):
    tasks.append(topic)


def show_tasks(tasks):
    for i in range(len(tasks)):
        print(str(i + 1) + ". " + tasks[i])


def count_tasks(tasks):
    return len(tasks)

def is_empty(tasks):
    if len(tasks) == 0:
        return True
    else:
         return False


tasks = ["学习Python", "了解大模型API"]

add_task(tasks, "学习Agent")

show_tasks(tasks)

count = count_tasks(tasks)

print("任务总数：" + str(count))
print(is_empty(tasks))