while True:
    topic=input("请输入你想学习的方向：")
    if topic=="Agent":
        print("推荐学习：Python、API、工具调用")
    elif topic=="Python":
        print("推荐先学习变量函数和文件操作")
    elif topic=="退出":
        break
    else:
        print("暂时没有这个方向的学习计划")
print("学习助手已关闭")