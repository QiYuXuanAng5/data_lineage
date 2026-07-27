"""
解析 CREATE TABLE 语句，提取所有字段信息，存入 MySQL
用法：python 4_parse_columns.py
前置：先执行 5_建表_字段信息.sql 建表
"""
import os
import re
import pymysql

# ============= 配置 =============
SQL_DIR = "C:/Users/Lenovo/Desktop/数仓构建SQL"
DB_CONFIG = {
    "host": "localhost", "port": 3306, "user": "root",
    "password": "123456", "database": "data_lineage", "charset": "utf8mb4"
}
# ==============================

# 匹配完整列定义的正则：
#  `column_name` TYPE [COMMENT '...'] [,]
COLUMN_RE = re.compile(
    r"`(\w+)`\s+"
    r"([^,]+?)"
    r"(?:\s+COMMENT\s+'((?:[^'\\]|\\.)*)')?"
    r"\s*,?\s*$",
    re.IGNORECASE | re.MULTILINE
)


def extract_columns(sql_text):
    """从 CREATE TABLE 语句中提取所有列定义"""
    # 去掉注释行
    text = re.sub(r'--.*', '', sql_text)

    # 定位 CREATE TABLE 的括号体
    # 找到第一个左括号，然后逐字符匹配找到配对的右括号
    start = text.find('(')
    if start == -1:
        return []

    depth = 0
    end = -1
    for i in range(start, len(text)):
        if text[i] == '(':
            depth += 1
        elif text[i] == ')':
            depth -= 1
            if depth == 0:
                end = i
                break

    if end == -1:
        return []

    body = text[start+1:end]

    # 按顶层的逗号分割列定义（不在 <> () 内）
    columns = split_top_level_commas(body)

    results = []
    order = 0
    for col in columns:
        col = col.strip()
        if not col:
            continue
        # 跳过非列定义行（PARTITIONED BY, ROW FORMAT, STORED AS 等）
        if not col.startswith('`'):
            continue

        # 提取字段名
        name_match = re.match(r"`(\w+)`", col)
        if not name_match:
            continue
        name = name_match.group(1)

        # 提取 COMMENT
        comment = ''
        comment_match = re.search(
            r"COMMENT\s+'((?:[^'\\]|\\.)*)'",
            col, re.IGNORECASE
        )
        if comment_match:
            comment = comment_match.group(1)

        # 提取类型：字段名后到 COMMENT 或行尾之间的部分
        type_str = col[name_match.end():].strip()
        # 去掉结尾的逗号
        type_str = re.sub(r',\s*$', '', type_str)
        # 去掉 COMMENT 部分
        type_str = re.sub(
            r"\s+COMMENT\s+'((?:[^'\\]|\\.)*)'\s*$",
            '', type_str, flags=re.IGNORECASE
        ).strip()

        if not type_str:
            continue

        # 截断过长的复杂类型
        if len(type_str) > 200:
            type_str = type_str[:200] + '...'

        results.append((name, type_str, comment, order))
        order += 1

    return results


def split_top_level_commas(text):
    """按顶层的逗号分割，忽略 <>, (), 内的逗号"""
    parts = []
    depth_angle = 0
    depth_paren = 0
    current = []
    for ch in text:
        if ch == '<':
            depth_angle += 1
            current.append(ch)
        elif ch == '>':
            depth_angle -= 1
            current.append(ch)
        elif ch == '(':
            depth_paren += 1
            current.append(ch)
        elif ch == ')':
            depth_paren -= 1
            current.append(ch)
        elif ch == ',' and depth_angle == 0 and depth_paren == 0:
            parts.append(''.join(current))
            current = []
        else:
            current.append(ch)
    if current:
        remaining = ''.join(current).strip()
        if remaining:
            parts.append(remaining)
    return parts


def extract_table_comment(sql_text):
    """提取表级注释，如 COMMENT '订单主表信息'"""
    # 匹配 ) COMMENT '...' 或 ) COMMENT='...' 或 ) COMMENT "..."
    m = re.search(
        r"\)\s*COMMENT\s*[=]?\s*'((?:[^'\\]|\\.)*)'",
        sql_text, re.IGNORECASE
    )
    if m:
        return m.group(1)
    # 尝试双引号
    m = re.search(
        r"\)\s*COMMENT\s*[=]?\s*\"((?:[^\"\\]|\\.)*)\"",
        sql_text, re.IGNORECASE
    )
    if m:
        return m.group(1)
    return ''


def save_to_mysql(columns_data, table_comments):
    """存入 table_column 表，同时更新 lineage_node 的表注释"""
    conn = pymysql.connect(**DB_CONFIG)
    cursor = conn.cursor()

    # 1. 更新表注释
    updated_desc = 0
    for table_name, comment in table_comments.items():
        if comment:
            try:
                cursor.execute(
                    "UPDATE lineage_node SET description = %s "
                    "WHERE table_name = %s AND description = ''",
                    (comment, table_name)
                )
                if cursor.rowcount > 0:
                    updated_desc += 1
            except Exception as e:
                print(f"  更新注释失败 {table_name}: {e}")

    # 2. 增量插入字段（同上）

    inserted = 0
    for table_name, cols in columns_data.items():
        for col_name, col_type, col_comment, col_order in cols:
            try:
                cursor.execute(
                    "INSERT IGNORE INTO table_column "
                    "(table_name, column_name, column_type, column_comment, column_order) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (table_name, col_name, col_type, col_comment, col_order)
                )
                if cursor.rowcount > 0:
                    inserted += 1
            except Exception as e:
                print(f"  入库失败 {table_name}.{col_name}: {e}")

    conn.commit()
    cursor.close()
    conn.close()
    return inserted


def main():
    print("=" * 50)
    print("字段信息解析开始")
    print("=" * 50)

    total_files = 0
    parsed_files = 0
    all_columns = {}
    table_comments = {}
    skipped_files = []

    for root, dirs, files in os.walk(SQL_DIR):
        for f in sorted(files):
            if not f.endswith('.sql'):
                continue

            filepath = os.path.join(root, f)
            table_name = f.replace('.sql', '')
            total_files += 1

            try:
                with open(filepath, 'r', encoding='utf-8') as fh:
                    content = fh.read()
            except Exception as e:
                skipped_files.append((table_name, str(e)))
                continue

            if 'CREATE' not in content.upper():
                skipped_files.append((table_name, '无 CREATE TABLE'))
                continue

            # 提取表注释
            comment = extract_table_comment(content)
            if comment:
                table_comments[table_name] = comment

            cols = extract_columns(content)
            if cols:
                all_columns[table_name] = cols
                parsed_files += 1

                # 取第一个字段的注释做摘要
                preview = cols[0][2] if cols[0][2] else cols[0][0]
                desc = f" ({comment})" if comment else ""
                print(f"  [{parsed_files}] {table_name}: {len(cols)} 个字段{desc}")
            else:
                skipped_files.append((table_name, '未解析到字段'))

    if all_columns:
        inserted = save_to_mysql(all_columns, table_comments)
        total_cols = sum(len(v) for v in all_columns.values())
        print(f"\n{'=' * 50}")
        print(f"解析完成！")
        print(f"  扫描文件: {total_files}")
        print(f"  解析成功: {parsed_files} 张表, {total_cols} 个字段")
        print(f"  入库成功: {inserted} 条")
    else:
        print(f"\n未解析到任何字段")

    if skipped_files:
        print(f"\n跳过 {len(skipped_files)} 个文件（无 CREATE TABLE 定义）:")
        for name, reason in skipped_files[:5]:
            print(f"  - {name}: {reason}")
        if len(skipped_files) > 5:
            print(f"  ... 还有 {len(skipped_files) - 5} 个")

    print(f"\n完成！")


if __name__ == '__main__':
    main()
