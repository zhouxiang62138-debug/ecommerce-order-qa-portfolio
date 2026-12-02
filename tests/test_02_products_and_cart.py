"""TC-PROD-001 ~ TC-PROD-007 & TC-CART-001 ~ TC-CART-011: 商品查询、管理与购物车测试。"""

from __future__ import annotations

import pytest

from tests.client import ApiClient
from tests.conftest import load_yaml

CART_DATA = load_yaml("cart_cases.yaml")


@pytest.mark.smoke
def test_prod_001_list_all_products(anon_client: ApiClient) -> None:
    """TC-PROD-001: 查询商品列表默认返回预置 4 个商品。"""
    resp = anon_client.list_products()
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 4
    assert len(body["items"]) == 4


@pytest.mark.regression
def test_prod_002_filter_products_by_status_and_keyword(anon_client: ApiClient) -> None:
    """TC-PROD-002: 按在售状态与关键词过滤商品准确。"""
    on_sale = anon_client.list_products(status="ON_SALE").json()
    assert on_sale["total"] == 3
    kw_res = anon_client.list_products(keyword="键盘").json()
    assert kw_res["total"] == 1
    assert kw_res["items"][0]["sku"] == "SKU-1001"


@pytest.mark.regression
def test_prod_003_get_product_detail_and_not_found(anon_client: ApiClient) -> None:
    """TC-PROD-003: 查询存在的商品返回 200，不存在商品返回 404。"""
    ok = anon_client.get_product(1)
    assert ok.status_code == 200
    assert ok.json()["sku"] == "SKU-1001"

    missing = anon_client.get_product(9999)
    assert missing.status_code == 404


@pytest.mark.security
def test_prod_004_buyer_cannot_create_product_or_adjust_stock(alice_client: ApiClient) -> None:
    """TC-PROD-004: 普通买家调用管理员新建商品及改库存接口返回 403。"""
    r1 = alice_client.create_product("SKU-9999", "非法商品", 1000, 10)
    assert r1.status_code == 403
    r2 = alice_client.adjust_stock(1, 10)
    assert r2.status_code == 403


@pytest.mark.regression
def test_prod_005_admin_create_product_and_duplicate_sku(admin_client: ApiClient) -> None:
    """TC-PROD-005: 管理员新建商品成功，重复 SKU 返回 409。"""
    r1 = admin_client.create_product("SKU-2001", "USB-C 扩展坞", 15900, 30)
    assert r1.status_code == 201
    assert r1.json()["stock"] == 30

    r2 = admin_client.create_product("SKU-2001", "重复扩展坞", 15900, 10)
    assert r2.status_code == 409


@pytest.mark.regression
def test_prod_006_admin_adjust_stock_success_and_negative_guard(admin_client: ApiClient) -> None:
    """TC-PROD-006: 管理员加减库存成功，扣减至负库存返回 400。"""
    inc = admin_client.adjust_stock(2, 5, "采购补货")
    assert inc.status_code == 200
    assert inc.json()["stock"] == 15

    neg = admin_client.adjust_stock(2, -100, "非法超扣")
    assert neg.status_code == 400


@pytest.mark.regression
def test_prod_007_pagination_bounds(anon_client: ApiClient) -> None:
    """TC-PROD-007: 分页参数按 page 和 page_size 正确切片。"""
    p1 = anon_client.list_products(page=1, page_size=2).json()
    p2 = anon_client.list_products(page=2, page_size=2).json()
    assert len(p1["items"]) == 2
    assert len(p2["items"]) == 2
    assert {i["id"] for i in p1["items"]}.isdisjoint({i["id"] for i in p2["items"]})


@pytest.mark.smoke
def test_cart_001_add_and_accumulate_quantity(alice_client: ApiClient) -> None:
    """TC-CART-001: 同商品多次加购数量累加且小计/总价计算精确。"""
    r1 = alice_client.add_cart_item(1, 2)
    assert r1.status_code == 201
    assert r1.json()["total_cents"] == 59800

    r2 = alice_client.add_cart_item(1, 1)
    assert r2.status_code == 201
    body = r2.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["quantity"] == 3
    assert body["total_cents"] == 89700


@pytest.mark.regression
def test_cart_002_accumulate_over_stock_rejected(alice_client: ApiClient) -> None:
    """TC-CART-002: 累加加购超过可用库存时应被拦截。"""
    assert alice_client.add_cart_item(2, 6).status_code == 201
    r2 = alice_client.add_cart_item(2, 5)  # total 11 > stock 10
    assert r2.status_code == 400


@pytest.mark.regression
@pytest.mark.parametrize("case", CART_DATA["add_cart_invalid"], ids=[c["case_id"] for c in CART_DATA["add_cart_invalid"]])
def test_cart_003_to_007_add_invalid_inputs(alice_client: ApiClient, case: dict) -> None:
    """TC-CART-003~007: 加购数量 <=0、不存在、下架、超库存边界拦截。"""
    resp = alice_client.add_cart_item(case["product_id"], case["quantity"])
    assert resp.status_code == case["expected_status"], f"{case['case_id']} got {resp.status_code}: {resp.text}"


@pytest.mark.regression
def test_cart_008_update_and_delete_cart_item(alice_client: ApiClient) -> None:
    """TC-CART-008: 修改购物车商品数量与删除条目正常生效。"""
    assert alice_client.add_cart_item(1, 2).status_code == 201
    upd = alice_client.update_cart_item(1, 4)
    assert upd.status_code == 200
    assert upd.json()["items"][0]["quantity"] == 4
    assert upd.json()["total_cents"] == 119600

    d = alice_client.delete_cart_item(1)
    assert d.status_code == 200
    assert d.json()["items"] == []
    assert d.json()["total_cents"] == 0


@pytest.mark.regression
def test_cart_009_update_missing_or_zero_quantity_rejected(alice_client: ApiClient) -> None:
    """TC-CART-009: 修改不存在条目返回 404，修改数量 <=0 返回 400。"""
    assert alice_client.update_cart_item(1, 2).status_code == 404
    assert alice_client.add_cart_item(1, 1).status_code == 201
    assert alice_client.update_cart_item(1, 0).status_code == 400


@pytest.mark.regression
def test_cart_010_delete_missing_cart_item_returns_404(alice_client: ApiClient) -> None:
    """TC-CART-010: 删除购物车不存在的商品返回 404。"""
    assert alice_client.delete_cart_item(1).status_code == 404


@pytest.mark.security
def test_cart_011_cart_isolated_between_users(alice_client: ApiClient, bob_client: ApiClient) -> None:
    """TC-CART-011: 不同用户的购物车数据相互隔离。"""
    assert alice_client.add_cart_item(1, 2).status_code == 201
    bob_cart = bob_client.get_cart().json()
    assert bob_cart["items"] == []
