"""TC-SEC-001 ~ TC-SEC-008: 越权访问控制与接口幂等性测试。"""

from __future__ import annotations

import pytest

from tests.client import ApiClient


@pytest.mark.security
def test_sec_001_bob_cannot_read_alice_order(alice_client: ApiClient, bob_client: ApiClient) -> None:
    """TC-SEC-001: 买家 bob 越权查看 alice 订单详情返回 403。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    resp = bob_client.get_order(order["id"])
    assert resp.status_code == 403


@pytest.mark.security
def test_sec_002_bob_cannot_pay_alice_order(alice_client: ApiClient, bob_client: ApiClient) -> None:
    """TC-SEC-002: 买家 bob 越权支付 alice 订单返回 403。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    resp = bob_client.pay_order(order["id"], order["total_cents"])
    assert resp.status_code == 403
    assert alice_client.get_order(order["id"]).json()["status"] == "PENDING"


@pytest.mark.security
def test_sec_003_bob_cannot_cancel_alice_order(alice_client: ApiClient, bob_client: ApiClient) -> None:
    """TC-SEC-003: 买家 bob 越权取消 alice 订单返回 403。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    resp = bob_client.cancel_order(order["id"])
    assert resp.status_code == 403
    assert alice_client.get_order(order["id"]).json()["status"] == "PENDING"


@pytest.mark.security
def test_sec_004_bob_cannot_refund_alice_order(alice_client: ApiClient, bob_client: ApiClient) -> None:
    """TC-SEC-004: 买家 bob 越权退款 alice 已支付订单返回 403。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.pay_order(order["id"], order["total_cents"]).status_code == 200
    resp = bob_client.refund_order(order["id"])
    assert resp.status_code == 403
    assert alice_client.get_order(order["id"]).json()["status"] == "PAID"


@pytest.mark.security
def test_sec_005_admin_can_inspect_buyer_order(alice_client: ApiClient, admin_client: ApiClient) -> None:
    """TC-SEC-005: 管理员账号可合法查阅任意买家订单详情。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    resp = admin_client.get_order(order["id"])
    assert resp.status_code == 200
    assert resp.json()["id"] == order["id"]


@pytest.mark.security
def test_sec_006_anonymous_cannot_access_cart_or_orders(anon_client: ApiClient) -> None:
    """TC-SEC-006: 未登录匿名请求访问购物车或订单接口返回 401。"""
    assert anon_client.get_cart().status_code == 401
    assert anon_client.list_orders().status_code == 401
    assert anon_client.create_order(items=[{"product_id": 1, "quantity": 1}]).status_code == 401


@pytest.mark.security
def test_sec_007_idempotency_key_prevents_duplicate_order_and_deduction(alice_client: ApiClient) -> None:
    """TC-SEC-007: 相同用户携带相同 Idempotency-Key 重试下单只扣一次库存且返回同一订单。"""
    key = "idem-retry-key-001"
    r1 = alice_client.create_order(items=[{"product_id": 1, "quantity": 2}], idempotency_key=key)
    r2 = alice_client.create_order(items=[{"product_id": 1, "quantity": 2}], idempotency_key=key)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.json()["idempotent_replayed"] is True
    assert alice_client.get_product(1).json()["stock"] == 48
    assert alice_client.list_orders().json()["total"] == 1


@pytest.mark.security
def test_sec_008_same_idempotency_key_isolated_across_different_users(
    alice_client: ApiClient, bob_client: ApiClient
) -> None:
    """TC-SEC-008: 不同用户使用相同的 Idempotency-Key 互不冲突。"""
    shared_key = "shared-idem-key-001"
    r1 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}], idempotency_key=shared_key)
    r2 = bob_client.create_order(items=[{"product_id": 1, "quantity": 1}], idempotency_key=shared_key)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]
    assert alice_client.get_product(1).json()["stock"] == 48
