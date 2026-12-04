from pathlib import Path
notes_dir = Path("notes")
for file_path in notes_dir.glob("*.md"):
    #如果没有这一段会怎么样
    with open(file_path, "r", encoding="utf-8") as file:
        content = file.read()

    print("文件名：", file_path.name)
    print(content)
    print("-" * 30)