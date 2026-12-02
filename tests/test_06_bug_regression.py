"""TC-BUG-001 ~ TC-BUG-006: 6 个已归档缺陷的定向回归验证用例（可配合 BUG_MODE 复现）。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.client import ApiClient
from tests.db_helper import query_one, run_all_consistency_checks


@pytest.mark.bug_regression
def test_bug_001_regression_cross_user_order_access_blocked(
    alice_client: ApiClient, bob_client: ApiClient
) -> None:
    """TC-BUG-001: 回归验证非订单本人访问 GET /api/orders/{id} 返回 403（BUG_MODE=BUG-001 可复现）。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    resp = bob_client.get_order(order["id"])
    assert resp.status_code == 403


@pytest.mark.bug_regression
def test_bug_002_regression_cancel_order_restores_stock_and_sql_check(
    alice_client: ApiClient, db_path: str
) -> None:
    """TC-BUG-002: 回归验证取消订单后库存与流水均恢复一致（BUG_MODE=BUG-002 可复现）。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 5}]).json()
    assert alice_client.get_product(1).json()["stock"] == 45
    assert alice_client.cancel_order(order["id"]).status_code == 200
    assert alice_client.get_product(1).json()["stock"] == 50
    checks = run_all_consistency_checks(db_path)
    for name, rows in checks.items():
        assert rows == [], f"{name} failed: {rows}"


@pytest.mark.bug_regression
def test_bug_003_regression_zero_and_negative_quantity_rejected(alice_client: ApiClient) -> None:
    """TC-BUG-003: 回归验证加购与下单数量 <= 0 返回 400（BUG_MODE=BUG-003 可复现）。"""
    assert alice_client.add_cart_item(1, 0).status_code == 400
    assert alice_client.add_cart_item(1, -3).status_code == 400
    assert alice_client.create_order(items=[{"product_id": 1, "quantity": 0}]).status_code == 400
    assert alice_client.create_order(items=[{"product_id": 1, "quantity": -1}]).status_code == 400


@pytest.mark.bug_regression
def test_bug_004_regression_concurrent_last_item_no_oversell(base_url: str, db_path: str) -> None:
    """TC-BUG-004: 回归验证并发抢购最后 1 件库存不会产生超卖订单（BUG_MODE=BUG-004 可复现）。"""
    c_a = ApiClient(base_url)
    c_b = ApiClient(base_url)
    assert c_a.login("alice", "Alice@123").status_code == 200
    assert c_b.login("bob", "Bob@123").status_code == 200

    def buy(token: str) -> int:
        return ApiClient(base_url, token=token).create_order(items=[{"product_id": 3, "quantity": 1}]).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(buy, [c_a.token, c_b.token, c_a.token, c_b.token]))

    assert results.count(201) == 1, f"Oversell detected! results={results}"
    assert results.count(409) == 3
    row = query_one(db_path, "SELECT COUNT(*) AS cnt FROM orders")
    assert row is not None and row["cnt"] == 1


@pytest.mark.bug_regression
def test_bug_005_regression_cancelled_order_cannot_be_paid(alice_client: ApiClient) -> None:
    """TC-BUG-005: 回归验证已取消订单再发起支付被拒绝返回 409（BUG_MODE=BUG-005 可复现）。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.cancel_order(order["id"]).status_code == 200
    pay_resp = alice_client.pay_order(order["id"], order["total_cents"])
    assert pay_resp.status_code == 409
    assert alice_client.get_order(order["id"]).json()["status"] == "CANCELLED"


@pytest.mark.bug_regression
def test_bug_006_regression_idempotency_key_blocks_duplicate_orders(alice_client: ApiClient) -> None:
    """TC-BUG-006: 回归验证相同 Idempotency-Key 重复下单仅创建 1 笔订单（BUG_MODE=BUG-006 可复现）。"""
    key = "bug006-idem-check"
    r1 = alice_client.create_order(items=[{"product_id": 2, "quantity": 1}], idempotency_key=key)
    r2 = alice_client.create_order(items=[{"product_id": 2, "quantity": 1}], idempotency_key=key)
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert alice_client.get_product(2).json()["stock"] == 9
    assert alice_client.list_orders().json()["total"] == 1
