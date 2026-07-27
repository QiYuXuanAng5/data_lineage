# =============================================
# 数据血缘解析脚本
# 功能：扫描 SQL 文件目录，解析表依赖关系，存入 MySQL
# 用法：python 2_lineage_parser.py
# 注意：先执行 1_建表.sql 建好数据库和表
# =============================================

import os
import sys
import argparse
import pymysql
from sqllineage.runner import LineageRunner

# ============= 配置（按你的环境改） =============
# 模式1：解析 ETL 脚本目录（HQL/SQL 文件内含 INSERT...SELECT）
SQL_DIR = "C:/Users/Lenovo/Desktop/数仓构建SQL"

# 模式2：直接导入已生成的血缘数据（由 generate_lineage_data.py 产出）
GENERATED_SQL = "C:/Users/Lenovo/Desktop/data_lineage/血缘数据_可直接执行.sql"

DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "123456",
    "database": "data_lineage",
    "charset": "utf8mb4"
}
# =============================================


def scan_sql_files(sql_dir):
    """扫描目录下所有 .sql 和 .hql 文件"""
    if not os.path.exists(sql_dir):
        print(f"目录不存在: {sql_dir}")
        return

    for root, dirs, files in os.walk(sql_dir):
        for f in files:
            if f.endswith('.sql') or f.endswith('.hql'):
                filepath = os.path.join(root, f)
                try:
                    with open(filepath, 'r', encoding='utf-8') as fh:
                        content = fh.read()
                    if content.strip():
                        yield content, f
                except Exception as e:
                    print(f"  跳过 {f}: {e}")


def extract_lineage(sql_text, file_name):
    """用 sqllineage 解析单条 SQL，提取表依赖"""
    try:
        result = LineageRunner(sql_text)
        sources = [str(t) for t in result.source_tables]
        targets = [str(t) for t in result.target_tables]

        edges = []
        for src in sources:
            for tgt in targets:
                edges.append((src, tgt, file_name, sql_text[:500]))

        if edges:
            action = "INSERT" if "INSERT" in sql_text.upper() else "查询"
            print(f"  [{action}] {file_name}")
            print(f"    上游: {sources}")
            print(f"    下游: {targets}")

        return edges
    except Exception as e:
        print(f"  解析失败 {file_name}: {e}")
        return []


def save_to_mysql(edges):
    """存入 MySQL"""
    conn = pymysql.connect(**DB_CONFIG)
    cursor = conn.cursor()

    inserted = 0
    for upstream, downstream, job, sql_text in edges:
        try:
            # 插入节点（自动忽略已存在的）
            for table in [upstream, downstream]:
                cursor.execute(
                    "INSERT IGNORE INTO lineage_node (table_name) VALUES (%s)",
                    (table,)
                )

            # 插入边（自动忽略重复的）
            cursor.execute(
                "INSERT IGNORE INTO lineage_edge "
                "(upstream_table, downstream_table, etl_job, sql_text) "
                "VALUES (%s, %s, %s, %s)",
                (upstream, downstream, job, sql_text)
            )
            if cursor.rowcount > 0:
                inserted += 1
        except Exception as e:
            print(f"  入库失败 {upstream} → {downstream}: {e}")

    conn.commit()
    cursor.close()
    conn.close()
    return inserted


def import_generated_data():
    """直接执行已生成的血缘数据 SQL 文件（由 generate_lineage_data.py 产出）"""
    if not os.path.exists(GENERATED_SQL):
        print(f"文件不存在: {GENERATED_SQL}")
        return 0

    print(f"正在导入: {GENERATED_SQL}")
    with open(GENERATED_SQL, 'r', encoding='utf-8') as f:
        sql_content = f.read()

    # 按分号拆分 SQL 语句，逐条执行
    statements = [s.strip() for s in sql_content.split(';') if s.strip()]
    conn = pymysql.connect(**DB_CONFIG)
    cursor = conn.cursor()
    count = 0
    for stmt in statements:
        # 跳过统计查询语句（SELECT 开头的不需要执行）
        if stmt.upper().startswith("SELECT"):
            continue
        try:
            cursor.execute(stmt)
            count += 1
        except Exception as e:
            # INSERT IGNORE 冲突是正常的，只报真正的错误
            if "Duplicate" not in str(e):
                print(f"  执行出错: {e}")

    conn.commit()
    cursor.close()
    conn.close()
    print(f"导入完成，执行 {count} 条 SQL 语句")
    return count


def main():
    parser = argparse.ArgumentParser(description="数据血缘解析工具")
    parser.add_argument(
        "--mode", choices=["parse", "import"], default="import",
        help="parse=解析SQL文件提取血缘, import=直接导入已生成的数据（默认）"
    )
    args = parser.parse_args()

    if args.mode == "import":
        print("=" * 50)
        print("数据血缘 - 导入已生成的数据")
        print("=" * 50)
        import_generated_data()
        return

    print("=" * 50)
    print("数据血缘解析开始")
    print("=" * 50)

    all_edges = []
    file_count = 0

    for sql_text, file_name in scan_sql_files(SQL_DIR):
        file_count += 1
        print(f"\n[{file_count}] 正在解析: {file_name}")
        edges = extract_lineage(sql_text, file_name)
        all_edges.extend(edges)

    if all_edges:
        count = save_to_mysql(all_edges)
        print(f"\n{'=' * 50}")
        print(f"解析完成！扫描 {file_count} 个文件，"
              f"新增 {count} 条血缘关系")
    else:
        print(f"\n扫描完成，共 {file_count} 个文件，未发现表依赖关系")


if __name__ == '__main__':
    main()
