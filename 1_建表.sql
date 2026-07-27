-- =============================================
-- 数据血缘系统 - MySQL 建表语句
-- =============================================

CREATE DATABASE IF NOT EXISTS data_lineage DEFAULT CHARSET utf8mb4;

USE data_lineage;

-- 表1：节点（所有表）
CREATE TABLE IF NOT EXISTS lineage_node (
    id INT AUTO_INCREMENT PRIMARY KEY,
    table_name VARCHAR(255) NOT NULL UNIQUE COMMENT '表名，如 dwd.dwd_order',
    layer VARCHAR(20) DEFAULT '' COMMENT '层级：ODS/DWD/DWS/ADS',
    description VARCHAR(500) DEFAULT '' COMMENT '备注说明',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) COMMENT '血缘节点表';

-- 表2：边（表间的依赖关系）
CREATE TABLE IF NOT EXISTS lineage_edge (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    upstream_table VARCHAR(255) NOT NULL COMMENT '上游表（被依赖）',
    downstream_table VARCHAR(255) NOT NULL COMMENT '下游表（依赖上游）',
    etl_job VARCHAR(255) DEFAULT '' COMMENT '产生该关系的任务名/hql文件名',
    sql_text TEXT COMMENT '原始 SQL，方便追溯',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_edge (upstream_table, downstream_table)
) COMMENT '血缘边表';

CREATE INDEX idx_upstream ON lineage_edge(upstream_table);
CREATE INDEX idx_downstream ON lineage_edge(downstream_table);

-- 表3：字段信息（表的所有字段定义）
CREATE TABLE IF NOT EXISTS table_column (
    id INT AUTO_INCREMENT PRIMARY KEY,
    table_name VARCHAR(255) NOT NULL COMMENT '归属表名',
    column_name VARCHAR(255) NOT NULL COMMENT '字段名',
    column_type VARCHAR(255) NOT NULL COMMENT '字段类型',
    column_comment VARCHAR(500) DEFAULT '' COMMENT '字段注释',
    column_order INT DEFAULT 0 COMMENT '字段顺序',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_table_column (table_name, column_name)
) COMMENT '字段信息表';

CREATE INDEX idx_tc_table ON table_column(table_name);
