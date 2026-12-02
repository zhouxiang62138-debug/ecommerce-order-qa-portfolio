-- 电商订单与库存管理系统 · 数据库一致性对账 SQL（兼容 SQLite 3 与 MySQL 8.0）
-- 约定：以下 6 组异常检测查询均应返回 0 行；若返回非空行，说明存在数据不一致或缺陷。

-- [CHECK-01] 订单主表总金额与订单明细汇总金额不一致校验
SELECT
    o.id AS order_id,
    o.order_no,
    o.total_cents,
    COALESCE(SUM(oi.subtotal_cents), 0) AS items_sum_cents
FROM orders o
LEFT JOIN order_items oi ON oi.order_id = o.id
GROUP BY o.id, o.order_no, o.total_cents
HAVING o.total_cents <> COALESCE(SUM(oi.subtotal_cents), 0);

-- [CHECK-02] 商品库存负值校验（正常不应出现任何负库存）
SELECT
    p.id AS product_id,
    p.sku,
    p.name,
    p.stock
FROM products p
WHERE p.stock < 0;

-- [CHECK-03] 商品当前库存与库存流水累计汇总不一致校验
SELECT
    p.id AS product_id,
    p.sku,
    p.name,
    p.stock AS current_stock,
    COALESCE(SUM(il.delta), 0) AS expected_stock_from_logs
FROM products p
LEFT JOIN inventory_logs il ON il.product_id = p.id
GROUP BY p.id, p.sku, p.name, p.stock
HAVING p.stock <> COALESCE(SUM(il.delta), 0);

-- [CHECK-04] 已支付/已退款订单与支付流水金额及状态不一致校验
SELECT
    o.id AS order_id,
    o.order_no,
    o.status AS order_status,
    o.total_cents,
    pr.status AS payment_status,
    pr.amount_cents
FROM orders o
LEFT JOIN payment_records pr ON pr.order_id = o.id
WHERE o.status IN ('PAID', 'REFUNDED')
  AND (
      pr.id IS NULL
      OR pr.amount_cents <> o.total_cents
      OR pr.status <> o.status
  );

-- [CHECK-05] 同用户同 Idempotency-Key 重复下单校验
SELECT
    o.user_id,
    o.idempotency_key,
    COUNT(*) AS duplicate_count
FROM orders o
WHERE o.idempotency_key IS NOT NULL
GROUP BY o.user_id, o.idempotency_key
HAVING COUNT(*) > 1;

-- [CHECK-06] 已取消或已退款订单缺失库存回滚流水校验
SELECT
    o.id AS order_id,
    o.order_no,
    o.status,
    COALESCE(SUM(CASE WHEN il.change_type = 'ORDER_DEDUCT' THEN ABS(il.delta) ELSE 0 END), 0) AS deducted_qty,
    COALESCE(SUM(CASE WHEN il.change_type IN ('ORDER_CANCEL_RESTORE', 'ORDER_REFUND_RESTORE') THEN il.delta ELSE 0 END), 0) AS restored_qty
FROM orders o
LEFT JOIN inventory_logs il ON il.order_id = o.id
WHERE o.status IN ('CANCELLED', 'REFUNDED')
GROUP BY o.id, o.order_no, o.status
HAVING deducted_qty <> restored_qty OR deducted_qty = 0;
