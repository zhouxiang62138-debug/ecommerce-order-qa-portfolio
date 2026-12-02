"""TC-ORD-001 ~ TC-ORD-018: 订单创建、支付、取消、退款全生命周期与状态机测试。"""

from __future__ import annotations

import pytest

from tests.client import ApiClient
from tests.conftest import load_yaml
from tests.db_helper import query_one

ORDER_DATA = load_yaml("order_cases.yaml")


@pytest.mark.smoke
def test_ord_001_cart_checkout_clears_cart_and_deducts_stock(alice_client: ApiClient) -> None:
    """TC-ORD-001: 从购物车下单成功，扣减库存并清空购物车。"""
    assert alice_client.add_cart_item(1, 2).status_code == 201
    assert alice_client.add_cart_item(2, 1).status_code == 201

    order_resp = alice_client.create_order()
    assert order_resp.status_code == 201
    order = order_resp.json()
    assert order["status"] == "PENDING"
    assert order["total_cents"] == 29900 * 2 + 189900
    assert len(order["items"]) == 2

    assert alice_client.get_cart().json()["items"] == []
    assert alice_client.get_product(1).json()["stock"] == 48
    assert alice_client.get_product(2).json()["stock"] == 9


@pytest.mark.smoke
def test_ord_002_direct_order_pay_and_refund_full_lifecycle(alice_client: ApiClient) -> None:
    """TC-ORD-002: 直接下单 -> 支付 -> 退款全链路状态与库存校验。"""
    created = alice_client.create_order(items=[{"product_id": 1, "quantity": 3}]).json()
    order_id = created["id"]
    assert created["status"] == "PENDING"
    assert alice_client.get_product(1).json()["stock"] == 47

    paid = alice_client.pay_order(order_id, created["total_cents"])
    assert paid.status_code == 200
    assert paid.json()["status"] == "PAID"
    assert paid.json()["payment"]["status"] == "PAID"

    refunded = alice_client.refund_order(order_id)
    assert refunded.status_code == 200
    assert refunded.json()["status"] == "REFUNDED"
    assert refunded.json()["payment"]["status"] == "REFUNDED"
    assert alice_client.get_product(1).json()["stock"] == 50


@pytest.mark.regression
def test_ord_003_direct_order_merges_duplicate_product_lines(alice_client: ApiClient) -> None:
    """TC-ORD-003: 请求体含重复商品 ID 时正确合并数量并校验总库存。"""
    resp = alice_client.create_order(
        items=[{"product_id": 2, "quantity": 4}, {"product_id": 2, "quantity": 3}]
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["items"][0]["quantity"] == 7
    assert body["total_cents"] == 189900 * 7
    assert alice_client.get_product(2).json()["stock"] == 3


@pytest.mark.regression
@pytest.mark.parametrize("case", ORDER_DATA["create_order_invalid"], ids=[c["case_id"] for c in ORDER_DATA["create_order_invalid"]])
def test_ord_004_to_009_create_order_invalid_inputs(alice_client: ApiClient, case: dict) -> None:
    """TC-ORD-004~009: 下单空列表、0/负数量、下架商品、超库存及不存在商品拦截。"""
    resp = alice_client.create_order(items=case["items"])
    assert resp.status_code == case["expected_status"], f"{case['case_id']} got {resp.status_code}: {resp.text}"


@pytest.mark.regression
def test_ord_010_empty_cart_checkout_rejected(alice_client: ApiClient) -> None:
    """TC-ORD-010: 空购物车直接结算下单返回 400。"""
    resp = alice_client.create_order()
    assert resp.status_code == 400


@pytest.mark.regression
def test_ord_011_cancel_pending_order_restores_stock_and_logs(alice_client: ApiClient, db_path: str) -> None:
    """TC-ORD-011: 取消待支付订单后状态变为 CANCELLED，库存与流水均正确回滚。"""
    order = alice_client.create_order(items=[{"product_id": 2, "quantity": 2}]).json()
    assert alice_client.get_product(2).json()["stock"] == 8

    cancel_resp = alice_client.cancel_order(order["id"])
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"
    assert alice_client.get_product(2).json()["stock"] == 10

    log_row = query_one(
        db_path,
        "SELECT delta, change_type FROM inventory_logs WHERE order_id = ? AND change_type = 'ORDER_CANCEL_RESTORE'",
        (order["id"],),
    )
    assert log_row is not None
    assert log_row["delta"] == 2


@pytest.mark.regression
def test_ord_012_pay_wrong_amount_rejected(alice_client: ApiClient) -> None:
    """TC-ORD-012: 支付金额小于或大于应付金额时返回 400 且订单保持 PENDING。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    under = alice_client.pay_order(order["id"], order["total_cents"] - 1)
    assert under.status_code == 400
    over = alice_client.pay_order(order["id"], order["total_cents"] + 1)
    assert over.status_code == 400
    assert alice_client.get_order(order["id"]).json()["status"] == "PENDING"


@pytest.mark.regression
def test_ord_013_repeat_pay_rejected(alice_client: ApiClient) -> None:
    """TC-ORD-013: 已支付订单重复支付返回 409。"""
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.pay_order(order["id"], order["total_cents"]).status_code == 200
    dup = alice_client.pay_order(order["id"], order["total_cents"])
    assert dup.status_code == 409


@pytest.mark.regression
def test_ord_014_cancel_paid_or_already_cancelled_order_rejected(alice_client: ApiClient) -> None:
    """TC-ORD-014: 已支付或已取消订单不可再次取消。"""
    o1 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.pay_order(o1["id"], o1["total_cents"]).status_code == 200
    assert alice_client.cancel_order(o1["id"]).status_code == 409

    o2 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.cancel_order(o2["id"]).status_code == 200
    assert alice_client.cancel_order(o2["id"]).status_code == 409


@pytest.mark.regression
def test_ord_015_refund_pending_or_cancelled_or_already_refunded_rejected(alice_client: ApiClient) -> None:
    """TC-ORD-015: 待支付、已取消、已退款订单再次退款均返回 409。"""
    o1 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.refund_order(o1["id"]).status_code == 409

    assert alice_client.cancel_order(o1["id"]).status_code == 200
    assert alice_client.refund_order(o1["id"]).status_code == 409

    o2 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.pay_order(o2["id"], o2["total_cents"]).status_code == 200
    assert alice_client.refund_order(o2["id"]).status_code == 200
    assert alice_client.refund_order(o2["id"]).status_code == 409


@pytest.mark.regression
def test_ord_016_list_orders_filtered_by_status(alice_client: ApiClient) -> None:
    """TC-ORD-016: 按订单状态筛选个人订单列表准确。"""
    o1 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    o2 = alice_client.create_order(items=[{"product_id": 1, "quantity": 1}]).json()
    assert alice_client.pay_order(o1["id"], o1["total_cents"]).status_code == 200

    paid_list = alice_client.list_orders(status_filter="PAID").json()
    pending_list = alice_client.list_orders(status_filter="PENDING").json()
    assert [x["id"] for x in paid_list["items"]] == [o1["id"]]
    assert [x["id"] for x in pending_list["items"]] == [o2["id"]]


@pytest.mark.regression
def test_ord_017_get_nonexistent_order_returns_404(alice_client: ApiClient) -> None:
    """TC-ORD-017: 查询不存在订单返回 404。"""
    assert alice_client.get_order(99999).status_code == 404


@pytest.mark.regression
def test_ord_018_order_rollback_atomicity_when_second_item_insufficient(alice_client: ApiClient) -> None:
    """TC-ORD-018: 多商品下单时若第二件库存不足，整单回滚且第一件库存不扣减。"""
    resp = alice_client.create_order(
        items=[
            {"product_id": 1, "quantity": 5},
            {"product_id": 3, "quantity": 2},  # stock is 1
        ]
    )
    assert resp.status_code == 409
    assert alice_client.get_product(1).json()["stock"] == 50
    assert alice_client.get_product(3).json()["stock"] == 1
    assert alice_client.list_orders().json()["total"] == 0


@pytest.mark.regression
def test_ord_019_admin_create_off_sale_product_cannot_be_ordered(
    admin_client: ApiClient, alice_client: ApiClient
) -> None:
    """TC-ORD-019: 管理员新增下架商品后，买家直接下单返回 400 且库存不变。"""
    # 1. 准备：管理员创建一个下架商品（价格 199.00 元 = 19900 分，库存 10）
    create_resp = admin_client.create_product(
        sku="SKU-OFF-01",
        name="下架测试商品",
        price_cents=19900,
        stock=10,
        status="OFF_SALE",
    )
    assert create_resp.status_code == 201
    product_id = create_resp.json()["id"]

    # 2. 执行：买家尝试直接下单购买 1 件
    order_resp = alice_client.create_order(
        items=[{"product_id": product_id, "quantity": 1}]
    )

    # 3. 断言：被拦截返回 400，且库存仍为 10
    assert order_resp.status_code == 400
    assert alice_client.get_product(product_id).json()["stock"] == 10

@pytest.mark.regression
def test_ord_020_double_cancel_restores_stock_only_once(alice_client: ApiClient) -> None:
    """TC-ORD-020: 连续两次取消订单，第二次返回 409 且库存只回滚一次。"""
    # 1. 准备：下单购买 3 件商品 1（初始库存 50 -> 扣减后 47）
    order = alice_client.create_order(items=[{"product_id": 1, "quantity": 3}]).json()
    assert alice_client.get_product(1).json()["stock"] == 47

    # 2. 第一次取消：成功并回滚库存到 50
    first_cancel = alice_client.cancel_order(order["id"])
    assert first_cancel.status_code == 200
    assert alice_client.get_product(1).json()["stock"] == 50

    # 3. 第二次取消：被拦截返回 409，库存保持 50 不会变成 53
    second_cancel = alice_client.cancel_order(order["id"])
    assert second_cancel.status_code == 409
    assert alice_client.get_product(1).json()["stock"] == 50