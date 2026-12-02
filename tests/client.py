"""HTTP API client wrapper for test suite."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import requests


class ApiClient:
    """Thin requests.Session wrapper with Bearer token management."""

    def __init__(self, base_url: str, token: Optional[str] = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.token = token

    def set_token(self, token: Optional[str]) -> None:
        self.token = token

    def _headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers: Dict[str, str] = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if extra:
            headers.update(extra)
        return headers

    def request(
        self,
        method: str,
        path: str,
        json: Any = None,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 10.0,
    ) -> requests.Response:
        url = f"{self.base_url}{path}"
        return self.session.request(
            method=method,
            url=url,
            json=json,
            params=params,
            headers=self._headers(headers),
            timeout=timeout,
        )

    def health(self) -> requests.Response:
        return self.request("GET", "/api/health")

    def reset_db(self) -> requests.Response:
        return self.request("POST", "/api/test/reset")

    def register(self, username: str, password: str) -> requests.Response:
        return self.request("POST", "/api/auth/register", json={"username": username, "password": password})

    def login(self, username: str, password: str) -> requests.Response:
        resp = self.request("POST", "/api/auth/login", json={"username": username, "password": password})
        if resp.status_code == 200:
            self.token = resp.json()["access_token"]
        return resp

    def me(self) -> requests.Response:
        return self.request("GET", "/api/auth/me")

    def list_products(self, **params: Any) -> requests.Response:
        return self.request("GET", "/api/products", params=params)

    def get_product(self, product_id: int) -> requests.Response:
        return self.request("GET", f"/api/products/{product_id}")

    def create_product(
        self, sku: str, name: str, price_cents: int, stock: int, status: str = "ON_SALE"
    ) -> requests.Response:
        return self.request(
            "POST",
            "/api/admin/products",
            json={"sku": sku, "name": name, "price_cents": price_cents, "stock": stock, "status": status},
        )

    def adjust_stock(self, product_id: int, delta: int, note: str = "测试调整") -> requests.Response:
        return self.request(
            "PATCH",
            f"/api/admin/products/{product_id}/stock",
            json={"delta": delta, "note": note},
        )

    def get_cart(self) -> requests.Response:
        return self.request("GET", "/api/cart")

    def add_cart_item(self, product_id: int, quantity: int) -> requests.Response:
        return self.request(
            "POST",
            "/api/cart/items",
            json={"product_id": product_id, "quantity": quantity},
        )

    def update_cart_item(self, product_id: int, quantity: int) -> requests.Response:
        return self.request(
            "PATCH",
            f"/api/cart/items/{product_id}",
            json={"quantity": quantity},
        )

    def delete_cart_item(self, product_id: int) -> requests.Response:
        return self.request("DELETE", f"/api/cart/items/{product_id}")

    def create_order(
        self,
        items: Optional[List[Dict[str, int]]] = None,
        idempotency_key: Optional[str] = None,
    ) -> requests.Response:
        extra = {"Idempotency-Key": idempotency_key} if idempotency_key is not None else None
        payload = {"items": items} if items is not None else {}
        return self.request("POST", "/api/orders", json=payload, headers=extra)

    def list_orders(self, status_filter: Optional[str] = None) -> requests.Response:
        params = {"status": status_filter} if status_filter else None
        return self.request("GET", "/api/orders", params=params)

    def get_order(self, order_id: int) -> requests.Response:
        return self.request("GET", f"/api/orders/{order_id}")

    def pay_order(self, order_id: int, amount_cents: int, channel: str = "MOCK_PAY") -> requests.Response:
        return self.request(
            "POST",
            f"/api/orders/{order_id}/pay",
            json={"amount_cents": amount_cents, "channel": channel},
        )

    def cancel_order(self, order_id: int) -> requests.Response:
        return self.request("POST", f"/api/orders/{order_id}/cancel")

    def refund_order(self, order_id: int) -> requests.Response:
        return self.request("POST", f"/api/orders/{order_id}/refund")
