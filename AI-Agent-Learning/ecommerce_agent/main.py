from order_tools import load_orders, search_order


orders=load_orders()

#无法访问json文件
if orders is None:
    print("无法加载订单数据，程序退出")
else:
    print("=== 订单查询系统启动（输入 q 退出）===")

    while True:
        # 在这里接收用户输入
        target_id=input("请输入订单编号：").strip()#函数中调用了strip,这里可以不用了

        if target_id.lower() == "q":
            print("程序已退出")
            break

        if not target_id:                  #空字符串(回车）是"假值"，not "" 为 True，三个空格不是空字符串
            print("订单编号不能为空")
        else:
            # 在这里调用 search_order()
            result = search_order(orders, target_id)

            # 在这里判断查询结果
            if result is not None:
                print("订单金额：", result["amount"])
                print("订单编号：", result["order_id"])
            
                print("订单状态：", result["status"])

            else:
                print("订单不存在")


