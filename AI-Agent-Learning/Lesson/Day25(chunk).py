#chunk 是 RAG 的检索粒度
from pathlib import Path

text = Path(r"D:\AI\AI-Agent-Learning\学习备忘录\2.txt").read_text(encoding="utf-8")
#read_text()是"打开→读→关闭"三步的缩写，比with open(...)少写两行。encoding="utf-8"不能省

chunk_size = 300
overlap = 50
step = chunk_size - overlap
#step是"下一块的起点往前挪多少"
#overlap(重叠):相邻两块重复多少字。作用是防止一句话正好落在切割点上，两边各拿半句、都读不懂,
#上面chunk 9 和 chunk 10就重叠了50 字,产出那行才两边都有。

chunks = []
start = 0
#分块
#chunks = [text[i:i + chunk_size] for i in range(0, len(text), chunk_size - overlap)]
while start < len(text):
    chunks.append(text[start:start + chunk_size])
    start += step

print("总字符:", len(text), "块数:", len(chunks))
#用来验证切块切得对不对
#enumerate是Python自带的函数，作用一句话：遍历时同时给你"序号"和"内容"
#i是序号（0、1、2…），c是那一块的内容。
for i, c in enumerate(chunks):
    print(i, len(c), c[:20].replace("\n", " "))
    #`.replace()` 不改原字符串
    ### 为什么是 20 而不是 300
#因为这一步的目的不是"读内容",是"认块",确认这一块从哪开始,有没有问题