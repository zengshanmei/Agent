def add_task(tasks, topic):
    tasks.append(topic)


def show_tasks(tasks):
    for i in range(len(tasks)):
        print(str(i + 1) + ". " + tasks[i])


def count_tasks(tasks):
    return len(tasks)