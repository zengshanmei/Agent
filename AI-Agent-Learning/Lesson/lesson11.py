from pathlib import Path

notes_dir = Path("notes")
all_notes = []

# 第一步：读取所有 Markdown 笔记
for file_path in notes_dir.glob("*.md"):
    with open(file_path, "r", encoding="utf-8") as file:
        content = file.read()

    all_notes.append({
        "filename": file_path.name,
        "content": content
    })

# 第二步：接收用户输入
keyword = input("请输入要搜索的关键词：")

# 第三步：搜索相关笔记
for note in all_notes:
    if keyword in note["content"]:
        found = True
        print("找到相关笔记：", note["filename"])
        print("笔记内容：", note["content"])
    else:
        found = False
        print("没有找到相关笔记")