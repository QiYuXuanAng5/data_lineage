"""
重新解析 数仓构建代码.docx → 按层/目录拆分成单个 .sql 文件（完整版）
按章节号确定层级：1=ods, 2=dim, 3=dwd, 4=dwm, 5=dws, 6=ads
"""
import re
import os
from docx import Document

DOCX_PATH = r"C:\Users\Lenovo\Desktop\数仓构建代码.docx"
OUTPUT_DIR = r"C:\Users\Lenovo\Desktop\数仓构建SQL"

# 章节号 → 层级映射
SECTION_LAYER = {
    "1": "ods", "2": "dim", "3": "dwd", "4": "dwm", "5": "dws", "6": "ads"
}


def sanitize_filename(name):
    name = re.sub(r'[\\/:*?"<>|]', '_', name)
    return name.strip() if name.strip() else "unknown"


def main():
    doc = Document(DOCX_PATH)
    lines = [p.text for p in doc.paragraphs]

    # 第一遍：定位各层起始段落
    current_layer = None
    layer_start = {}
    for i, text in enumerate(lines):
        # 匹配 "N " 或 "N层" 等章标题
        m = re.match(r"^(\d+)\s", text.strip())
        if m:
            num = m.group(1)
            if num in SECTION_LAYER:
                current_layer = SECTION_LAYER[num]
                layer_start[current_layer] = i

    layer_order = ["ods", "dim", "dwd", "dwm", "dws", "ads"]
    # 补充各层结束位置
    layer_ranges = []
    for j, layer in enumerate(layer_order):
        start = layer_start.get(layer)
        if start is None:
            continue
        end = len(lines)
        if j + 1 < len(layer_order):
            next_layer = layer_order[j + 1]
            if next_layer in layer_start:
                end = layer_start[next_layer]
        layer_ranges.append((layer, start, end))

    # 第二遍：解析每层的表
    tables = []  # [(table_name, layer, sql_text)]
    HEADING_RE = re.compile(r"^\d+(?:\.\d+)+\s+(.+)$")

    for layer, start, end in layer_ranges:
        current_table = None
        current_sql = []

        for i in range(start, end):
            text = lines[i].strip()
            if not text:
                continue

            # 检测表标题行 (如 "3.1.1 dwd_cms_amazon_email_full 客服域")
            h_match = HEADING_RE.match(text)
            if h_match:
                # 保存上一张表
                if current_table and current_sql:
                    sql_joined = "\n".join(current_sql).strip()
                    if sql_joined:
                        tables.append((current_table, layer, sql_joined))

                # 提取表名（标题中的第一个词）
                title = h_match.group(1).strip()
                table_name = title.split()[0] if title.split() else title
                # 去掉可能的序号尾缀
                table_name = re.sub(r"^\d+\.\d+\s+", "", table_name)
                current_table = table_name
                current_sql = []
                continue

            # SQL 内容行（非标题行、非纯章节行）
            if current_table:
                current_sql.append(text)

        # 最后一组
        if current_table and current_sql:
            sql_joined = "\n".join(current_sql).strip()
            if sql_joined:
                tables.append((current_table, layer, sql_joined))

    print(f"共解析出 {len(tables)} 张表")

    # 写入文件
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    by_layer = {}

    for table_name, layer, sql_text in tables:
        if layer not in by_layer:
            by_layer[layer] = []

        dir_path = os.path.join(OUTPUT_DIR, layer)
        os.makedirs(dir_path, exist_ok=True)

        filename = sanitize_filename(table_name) + ".sql"
        filepath = os.path.join(dir_path, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(sql_text)
            f.write("\n")

        by_layer[layer].append(table_name)

    print(f"\n生成目录: {OUTPUT_DIR}")
    for layer, tbls in sorted(by_layer.items()):
        print(f"  {layer}/ : {len(tbls)} 张表")

    print("\n完成!")
    return tables, by_layer


if __name__ == "__main__":
    main()
