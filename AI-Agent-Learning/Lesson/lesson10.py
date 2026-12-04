from pathlib import Path

notes_dir = Path("notes")
all_notes = []

for file_path in notes_dir.glob("*.md"):
    with open(file_path, "r", encoding="utf-8") as file:
        content = file.read()

    all_notes.append({
        "filename": file_path.name,
        "content": content
    })

print("共读取笔记数量：", len(all_notes))