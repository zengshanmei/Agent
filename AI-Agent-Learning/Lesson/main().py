import task_manager

tasks = ["学习Python", "了解大模型API"]

task_manager.add_task(tasks, "学习Agent")

task_manager.show_tasks(tasks)

print("任务总数：", task_manager.count_tasks(tasks))
