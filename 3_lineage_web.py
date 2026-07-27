# =============================================
# 数据血缘 Web 服务（后端 API + 前端页面）
# 一个文件全包，运行后浏览器打开 http://你服务器IP:5000
# 安装依赖：pip install flask flask-cors pymysql
# 启动：python 3_lineage_web.py
# =============================================

import os
from flask import Flask, jsonify, send_from_directory
import pymysql

# ============= 配置（按你的环境改） =============
DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "123456",
    "database": "data_lineage",
    "charset": "utf8mb4"
}
PORT = 5000
# =============================================

app = Flask(__name__)


def get_db():
    return pymysql.connect(**DB_CONFIG)


# ---- API ----

@app.route('/api/lineage/all')
def all_lineage():
    """获取所有节点和边，用于画全图"""
    conn = get_db()
    cursor = conn.cursor(pymysql.cursors.DictCursor)

    cursor.execute("SELECT table_name, layer, description FROM lineage_node")
    nodes = cursor.fetchall()

    cursor.execute(
        "SELECT id, upstream_table, downstream_table, etl_job "
        "FROM lineage_edge"
    )
    edges = cursor.fetchall()

    cursor.close()
    conn.close()
    return jsonify({"nodes": nodes, "edges": edges})


@app.route('/api/lineage/table')
def table_lineage():
    """获取某张表的上游和下游"""
    from flask import request

    table = request.args.get('name', '')
    if not table:
        return jsonify({"error": "缺少 name 参数"}), 400

    conn = get_db()
    cursor = conn.cursor(pymysql.cursors.DictCursor)

    cursor.execute(
        "SELECT DISTINCT upstream_table FROM lineage_edge "
        "WHERE downstream_table = %s",
        (table,)
    )
    upstream = [r['upstream_table'] for r in cursor.fetchall()]

    cursor.execute(
        "SELECT DISTINCT downstream_table FROM lineage_edge "
        "WHERE upstream_table = %s",
        (table,)
    )
    downstream = [r['downstream_table'] for r in cursor.fetchall()]

    cursor.close()
    conn.close()
    return jsonify({"table": table, "upstream": upstream, "downstream": downstream})


@app.route('/api/lineage/stats')
def stats():
    """统计信息"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM lineage_node")
    node_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM lineage_edge")
    edge_count = cursor.fetchone()[0]

    cursor.execute(
        "SELECT layer, COUNT(*) FROM lineage_node "
        "WHERE layer != '' GROUP BY layer ORDER BY layer"
    )
    layer_stats = {r[0]: r[1] for r in cursor.fetchall()}

    cursor.close()
    conn.close()
    return jsonify({
        "node_count": node_count,
        "edge_count": edge_count,
        "layer_stats": layer_stats
    })


@app.route('/api/table/columns')
def table_columns():
    """获取某张表的所有字段信息"""
    from flask import request

    table = request.args.get('name', '')
    if not table:
        return jsonify({"error": "缺少 name 参数"}), 400

    conn = get_db()
    cursor = conn.cursor(pymysql.cursors.DictCursor)

    cursor.execute(
        "SELECT column_name, column_type, column_comment, column_order "
        "FROM table_column WHERE table_name = %s "
        "ORDER BY column_order",
        (table,)
    )
    columns = cursor.fetchall()

    cursor.close()
    conn.close()
    return jsonify({"table_name": table, "columns": columns})


# ---- 前端页面 ----

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


# ---- 启动 ----

if __name__ == '__main__':
    print(f"数据血缘系统启动：http://0.0.0.0:{PORT}")
    print("前端页面：http://localhost:5000/")
    app.run(host='0.0.0.0', port=PORT, debug=False)
