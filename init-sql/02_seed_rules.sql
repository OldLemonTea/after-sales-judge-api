USE after_sales;

INSERT INTO rule_version (rule_code, version, condition_expr, conclusion, priority) VALUES
('R001', 1, '签收<=7天 AND 商品完好 AND 非定制品', '七天无理由，运费买家承担', 100),
('R002', 1, '签收<=15天 AND 质量问题 AND 证据齐全', '退货退款，运费商家承担', 90),
('R003', 1, '单价<20 AND 质量问题', '建议仅退款', 80),
('R004', 1, '近90天退款>=5次', '高风险，强制人工', 200),
('R005', 1, '超售后期', '拒绝，转协商', 150),
('R006', 1, '生鲜 OR 定制品 OR 已拆封贴身用品', '不支持七天无理由', 110);

INSERT INTO order_snapshot (order_no, user_id, total_amount, order_time, signed_time, status) VALUES
('ORD001', 'U001', 128.00, '2026-12-10 10:00:00', '2026-12-12 09:00:00', 'SIGNED'),
('ORD002', 'U002', 15.90,  '2026-12-13 14:00:00', '2026-12-14 10:00:00', 'SIGNED');

INSERT INTO product_snapshot (order_no, sku_id, sku_name, category, unit_price, is_custom, is_fresh, snapshot_time) VALUES
('ORD001', 'SKU001', '陶瓷杯', '家居', 128.00, 0, 0, '2026-12-10 10:00:00'),
('ORD002', 'SKU002', '生鲜苹果', '生鲜', 15.90, 0, 1, '2026-12-13 14:00:00');

INSERT INTO work_order (order_no, user_id, description, request_type, status) VALUES
('ORD001', 'U001', '收到的杯子有异味，要求退货', 'RETURN', 'CREATED'),
('ORD002', 'U002', '苹果不新鲜，要求退款', 'REFUND', 'CREATED');

INSERT INTO evidence (work_order_id, type, file_url) VALUES
(1, 'IMAGE', '/mock/evidence/cup1.jpg'),
(2, 'IMAGE', '/mock/evidence/apple1.jpg');