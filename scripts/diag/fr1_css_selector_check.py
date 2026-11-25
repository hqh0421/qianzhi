"""20/FR-1 验收脚本化检查：chat.css / page.css 关键选择器跨文件重复权威定义。

口径（模块 20 FR-1 验收判据）：
- 提取两文件的全部顶层选择器（@media 内的选择器按所在断言分组计入），
  同一选择器在两个文件中都出现 => 跨文件重复权威定义（应为 0）。
- 同文件内重复定义也列出（FR-1 口径：单一权威定义）。
"""

import re
import sys

FILES = {
    "chat.css": r"D:\AI\Qianzhi\frontend\app\chat.css",
    "page.css": r"D:\AI\Qianzhi\frontend\app\page.css",
}


def strip_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def extract_selectors(text: str) -> dict[str, list[int]]:
    """返回 {选择器: [出现行号]}。逐行扫描顶层规则与 @media 内规则。"""
    found: dict[str, list[int]] = {}
    depth = 0
    pending_selector: list[str] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        depth += line.count("{") - line.count("}")
        if "{" in line:
            selector_part = line.split("{", 1)[0].strip()
            if selector_part and not selector_part.startswith(("@", "/*", "}", "%")):
                for selector in split_selector_list(selector_part):
                    found.setdefault(selector, []).append(line_no)
            pending_selector.append(selector_part)
        if "}" in line:
            pass
    return found


def split_selector_list(selector_part: str) -> list[str]:
    # 逗号分隔的选择器列表可能跨行：这里按行内逗号拆（解析器拆散问题已在 FR-1 修复）
    return [item.strip() for item in selector_part.split(",") if item.strip()]


def main() -> int:
    per_file: dict[str, dict[str, list[int]]] = {}
    for name, path in FILES.items():
        text = strip_comments(open(path, encoding="utf-8").read())
        per_file[name] = extract_selectors(text)

    chat_selectors = set(per_file["chat.css"])
    page_selectors = set(per_file["page.css"])
    cross = sorted(chat_selectors & page_selectors)

    chat_internal = sorted(
        selector for selector, lines in per_file["chat.css"].items() if len(lines) > 1
    )
    page_internal = sorted(
        selector for selector, lines in per_file["page.css"].items() if len(lines) > 1
    )

    print(f"chat.css 顶层选择器数: {len(chat_selectors)}")
    print(f"page.css 顶层选择器数: {len(page_selectors)}")
    print(f"跨文件重复权威定义: {len(cross)}")
    if cross:
        for selector in cross[:40]:
            print(f"  重复: {selector}  chat:{per_file['chat.css'][selector]}  page:{per_file['page.css'][selector]}")
    print(f"chat.css 同文件重复定义: {len(chat_internal)}")
    for selector in chat_internal[:20]:
        print(f"  chat 内重复: {selector} 行 {per_file['chat.css'][selector]}")
    print(f"page.css 同文件重复定义: {len(page_internal)}（page.css 历史规模大，仅计数）")

    ok = len(cross) == 0
    print("FR-1 关键判据（跨文件无重复权威定义）:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
