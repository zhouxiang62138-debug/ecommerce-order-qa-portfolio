"""TC-CON-001 ~ TC-CON-008: 多线程并发防超卖与 SQL 全链路一致性校验。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import List

import pytest

from tests.client import ApiClient
from tests.db_helper import query_one, run_all_consistency_checks


@pytest.mark.concurrency
def test_con_001_concurrent_flash_sale_prevents_overselling(base_url: str, db_path: str) -> None:
    """TC-CON-001: 10 线程并发抢购库存为 1 的限量商品，仅 1 笔成功，库存归零且无超卖。"""
    tokens: List[str] = []
    for uname, pwd in [("alice", "Alice@123"), ("bob", "Bob@123")]:
        c = ApiClient(base_url)
        assert c.login(uname, pwd).status_code == 200
        tokens.append(c.token or "")

    def attempt_buy(idx: int) -> int:
        c = ApiClient(base_url, token=tokens[idx % 2])
        resp = c.create_order(items=[{"product_id": 3, "quantity": 1}])
        return resp.status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(attempt_buy, range(10)))

    success_count = sum(1 for s in statuses if s == 201)
    conflict_count = sum(1 for s in statuses if s == 409)
    assert success_count == 1, f"Expected exactly 1 success, got statuses={statuses}"
    assert conflict_count == 9, f"Expected 9 conflict rejections, got statuses={statuses}"

    prod = query_one(db_path, "SELECT stock FROM products WHERE id = 3")
    assert prod is not None and prod["stock"] == 0
    order_cnt = query_one(db_path, "SELECT COUNT(*) AS cnt FROM orders")
    assert order_cnt is not None and order_cnt["cnt"] == 1


@pytest.mark.concurrency
def test_con_002_concurrent_multi_buyer_partial_stock_exact_accounting(base_url: str, db_path: str) -> None:
    """TC-CON-002: 8 个线程并发各购买 2 件（总库存 10 件），最多 5 笔成功且最终库存为 0。"""
    c1 = ApiClient(base_url)
    c2 = ApiClient(base_url)
    assert c1.login("alice", "Alice@123").status_code == 200
    assert c2.login("bob", "Bob@123").status_code == 200
    tokens = [c1.token, c2.token]

    def attempt(idx: int) -> int:
        c = ApiClient(base_url, token=tokens[idx % 2])
        return c.create_order(items=[{"product_id": 2, "quantity": 2}]).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(attempt, range(8)))

    assert statuses.count(201) == 5, f"statuses={statuses}"
    assert statuses.count(409) == 3, f"statuses={statuses}"
    prod = query_one(db_path, "SELECT stock FROM products WHERE id = 2")
    assert prod is not None and prod["stock"] == 0


@pytest.mark.consistency
def test_con_003_sql_check_01_order_total_matches_items(alice_client: ApiClient, db_path: str) -> None:
    """TC-CON-003: 执行 SQL CHECK-01 验证订单主表总金额与明细汇总一致。"""
    assert alice_client.create_order(items=[{"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1}]).status_code == 201
    checks = run_all_consistency_checks(db_path)
    key = next(k for k in checks if k.startswith("CHECK-01"))
    assert checks[key] == []


@pytest.mark.consistency
def test_con_004_sql_check_02_no_negative_stock(alice_client: ApiClient, db_path: str) -> None:
    """TC-CON-004: 执行 SQL CHECK-02 验证全库无任何负库存记录。"""
    assert alice_client.create_order(items=[{"product_id": 3, "quantity": 1}]).status_code == 201
    checks = run_all_consistency_checks(db_path)
    key = next(k for k in checks if k.startswith("CHECK-02"))
    assert checks[key] == []


@pytest.mark.consistency
def test_con_005_sql_check_03_stock_matches_inventory_logs_sum(
    alice_client: ApiClient, admin_client: ApiClient, db_path: str
) -> None:
    """TC-CON-005: 经下单、取消、退款与管理员补货组合操作后，SQL CHECK-03 库存与流水汇总完全一致。"""
    assert admin_client.adjust_stock(1, 10, "补货").status_code == 200
    o1 = alice_client.create_order(items=[{"product_id": 1, "quantity": 4}]).json()
    assert alice_client.cancel_order(o1["id"]).status_code == 200

    o2 = alice_client.create_order(items=[{"product_id": 1, "quantity": 3}]).json()
    assert alice_client.pay_order(o2["id"], o2["total_cents"]).status_code == 200
    assert alice_client.refund_order(o2["id"]).status_code == 200

    o3 = alice_client.create_order(items=[{"product_id": 1, "quantity": 2}]).json()
    assert alice_client.pay_order(o3["id"], o3["total_cents"]).status_code == 200

    checks = run_all_consistency_checks(db_path)
    key = next(k for k in checks if k.startswith("CHECK-03"))
    assert checks[key] == []


@pytest.mark.consistency
def test_con_006_sql_check_04_payment_records_consistent(alice_client: ApiClient, db_path: str) -> None:
    """TC-CON-006: 执行 SQL CHECK-04 验证已支付和已退款订单的支付流水金额与状态一致。"""
    o1 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.pay_order(o1["id"], o1["total_cents"]).status_code == 200
    o2 = alice_client.create_order(items=[{"product_id": 2, "quantity": 1}]).json()
    assert alice_client.pay_order(o2["id"], o2["total_cents"]).status_code == 200
    assert alice_client.refund_order(o2["id"]).status_code == 200

    checks = run_all_consistency_checks(db_path)
    key = next(k for k in checks if k.startswith("CHECK-04"))
    assert checks[key] == []


@pytest.mark.consistency
def test_con_007_sql_check_05_no_duplicate_idempotency_orders(alice_client: ApiClient, db_path: str) -> None:
    """TC-CON-007: 执行 SQL CHECK-05 验证无同用户同幂等键重复订单。"""
    for _ in range(3):
        assert alice_client.create_order(items=[{"product_id": 1, "quantity": 1}], idempotency_key="sql-idem-01").status_code == 201
    checks = run_all_consistency_checks(db_path)
    key = next(k for k in checks if k.startswith("CHECK-05"))
    assert checks[key] == []


@pytest.mark.consistency
def test_con_008_full_6_sql_checks_pass_after_mixed_workload(
    alice_client: ApiClient, bob_client: ApiClient, admin_client: ApiClient, db_path: str
) -> None:
    """TC-CON-008: 混合业务场景结束后执行全部 6 项 SQL 一致性校验均返回 0 异常行。"""
    assert admin_client.adjust_stock(2, 5, "备货").status_code == 200
    o_a = alice_client.create_order(items=[{"product_id": 1, "quantity": 2}], idempotency_key="mix-1").json()
    assert alice_client.pay_order(o_a["id"], o_a["total_cents"]).status_code == 200
    o_b = bob_client.create_order(items=[{"product_id": 2, "quantity": 3}]).json()
    assert bob_client.cancel_order(o_b["id"]).status_code == 200

    checks = run_all_consistency_checks(db_path)
    assert len(checks) == 6
    for check_name, anomalies in checks.items():
        assert anomalies == [], f"{check_name} detected anomalies: {anomalies}"
