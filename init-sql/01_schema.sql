SET NAMES utf8mb4;
USE after_sales;

CREATE TABLE order_snapshot (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  order_no VARCHAR(64) NOT NULL UNIQUE,
  user_id VARCHAR(64) NOT NULL,
  total_amount DECIMAL(10,2) NOT NULL,
  order_time DATETIME NOT NULL,
  signed_time DATETIME NULL,
  status VARCHAR(32) NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE product_snapshot (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  order_no VARCHAR(64) NOT NULL,
  sku_id VARCHAR(64) NOT NULL,
  sku_name VARCHAR(255) NOT NULL,
  category VARCHAR(64) NOT NULL,
  unit_price DECIMAL(10,2) NOT NULL,
  is_custom TINYINT(1) DEFAULT 0,
  is_fresh TINYINT(1) DEFAULT 0,
  snapshot_time DATETIME NOT NULL,
  INDEX idx_order (order_no)
);

CREATE TABLE work_order (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  order_no VARCHAR(64) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  description TEXT NOT NULL,
  request_type VARCHAR(32) NOT NULL,
  category_l1 VARCHAR(32) NULL,
  category_l2 VARCHAR(64) NULL,
  category_conf DECIMAL(4,3) NULL,
  risk_level VARCHAR(16) DEFAULT 'LOW',
  status VARCHAR(32) DEFAULT 'CREATED',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_order (order_no),
  INDEX idx_status (status)
);

CREATE TABLE evidence (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  work_order_id BIGINT NOT NULL,
  type VARCHAR(32) NOT NULL,
  file_url VARCHAR(500) NOT NULL,
  uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_wo (work_order_id)
);

CREATE TABLE rule_version (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  rule_code VARCHAR(16) NOT NULL,
  version INT NOT NULL,
  condition_expr TEXT NOT NULL,
  conclusion VARCHAR(255) NOT NULL,
  priority INT DEFAULT 100,
  enabled TINYINT(1) DEFAULT 1,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_code_ver (rule_code, version)
);

CREATE TABLE judge_result (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  work_order_id BIGINT NOT NULL,
  ai_suggestion JSON NULL,
  ai_confidence DECIMAL(4,3) NULL,
  hit_rules JSON NULL,
  manual_conclusion JSON NULL,
  final_action VARCHAR(64) NULL,
  is_modified TINYINT(1) DEFAULT 0,
  modify_reason VARCHAR(500) NULL,
  judged_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_wo (work_order_id)
);

CREATE TABLE tool_call_log (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  work_order_id BIGINT NOT NULL,
  tool_name VARCHAR(64) NOT NULL,
  request_params JSON NULL,
  response_summary JSON NULL,
  success TINYINT(1) DEFAULT 1,
  cost_ms INT NULL,
  called_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_wo (work_order_id)
);