"""FastAPI E-Commerce Order & Inventory System Under Test (SUT)."""

from __future__ import annotations

import os
import secrets
import time
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from sut.auth import create_access_token, decode_access_token, hash_password, verify_password
from sut.db import db_session, ensure_seeded, reset_and_seed, utc_now_iso

security_scheme = HTTPBearer(auto_error=False)


def get_bug_mode() -> str:
    return os.environ.get("BUG_MODE", "").strip().upper()


def test_hooks_enabled() -> bool:
    return os.environ.get("ENABLE_TEST_HOOKS", "0").strip() == "1"


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_seeded()
    yield


app = FastAPI(
    title="电商订单与库存管理系统 (SUT)",
    version="1.0.0",
    description="用于软件测试作品集的本地被测系统，覆盖鉴权、购物车、订单状态机、并发扣库存与 SQL 对账。",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    username: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateProductRequest(BaseModel):
    sku: str
    name: str
    price_cents: int
    stock: int
    status: str = "ON_SALE"


class AdjustStockRequest(BaseModel):
    delta: int
    note: str = "管理员库存调整"


class CartAddRequest(BaseModel):
    product_id: int
    quantity: int


class CartUpdateRequest(BaseModel):
    quantity: int


class OrderItemInput(BaseModel):
    product_id: int
    quantity: int


class CreateOrderRequest(BaseModel):
    items: Optional[List[OrderItemInput]] = None


class PayOrderRequest(BaseModel):
    amount_cents: int
    channel: str = "MOCK_PAY"


# ---------------------------------------------------------------------------
# Auth Dependencies
# ---------------------------------------------------------------------------


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> Dict[str, Any]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未提供有效的认证凭证")
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token 无效或已过期")
    with db_session() as conn:
        user = conn.execute(
            "SELECT id, username, role, created_at FROM users WHERE id = ?",
            (payload["sub"],),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
        return dict(user)


def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return user


# ---------------------------------------------------------------------------
# Basic & Test Hooks
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def index_page() -> str:
    return (
        "<html><head><meta charset='utf-8'><title>电商订单与库存系统</title></head>"
        "<body><h1>电商订单与库存管理系统 (SUT)</h1>"
        "<p>服务运行正常。接口文档请访问 <a href='/docs'>/docs</a>，健康检查 <a href='/api/health'>/api/health</a>。</p>"
        "</body></html>"
    )


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "bug_mode": get_bug_mode() or "NONE",
        "test_hooks": test_hooks_enabled(),
    }


@app.post("/api/test/reset")
def reset_test_database() -> Dict[str, Any]:
    if not test_hooks_enabled():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="测试重置接口未启用")
    reset_and_seed()
    return {"status": "reset_ok"}


# ---------------------------------------------------------------------------
# Auth Endpoints
# ---------------------------------------------------------------------------


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest) -> Dict[str, Any]:
    username = req.username.strip()
    if len(username) < 3 or len(username) > 32:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名长度需在 3 到 32 字符之间")
    if len(req.password) < 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="密码长度不能少于 6 位")

    now = utc_now_iso()
    pw_hash = hash_password(req.password)
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="用户名已存在")
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, 'buyer', ?)",
            (username, pw_hash, now),
        )
        user_id = cur.lastrowid
    return {"id": user_id, "username": username, "role": "buyer", "created_at": now}


@app.post("/api/auth/login")
def login(req: LoginRequest) -> Dict[str, Any]:
    username = req.username.strip()
    with db_session() as conn:
        user = conn.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    token = create_access_token(user["id"], user["username"], user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user["id"], "username": user["username"], "role": user["role"]},
    }


@app.get("/api/auth/me")
def get_me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return user


# ---------------------------------------------------------------------------
# Product Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/products")
def list_products(
    keyword: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Dict[str, Any]:
    clauses: List[str] = []
    params: List[Any] = []
    if keyword:
        clauses.append("(name LIKE ? OR sku LIKE ?)")
        like_val = f"%{keyword.strip()}%"
        params.extend([like_val, like_val])
    if status_filter:
        clauses.append("status = ?")
        params.append(status_filter)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size

    with db_session() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS cnt FROM products {where_sql}", params).fetchone()["cnt"]
        rows = conn.execute(
            f"SELECT id, sku, name, price_cents, stock, status, created_at, updated_at "
            f"FROM products {where_sql} ORDER BY id ASC LIMIT ? OFFSET ?",
            [*params, page_size, offset],
        ).fetchall()
    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@app.get("/api/products/{product_id}")
def get_product(product_id: int) -> Dict[str, Any]:
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, sku, name, price_cents, stock, status, created_at, updated_at FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="商品不存在")
    return dict(row)


@app.post("/api/admin/products", status_code=status.HTTP_201_CREATED)
def create_product(req: CreateProductRequest, _: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    if req.price_cents < 0 or req.stock < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="价格和库存不能为负数")
    if req.status not in ("ON_SALE", "OFF_SALE"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="商品状态仅支持 ON_SALE / OFF_SALE")
    now = utc_now_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM products WHERE sku = ?", (req.sku.strip(),)).fetchone()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU 已存在")
        conn.execute("BEGIN IMMEDIATE;")
        try:
            cur = conn.execute(
                """
                INSERT INTO products (sku, name, price_cents, stock, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (req.sku.strip(), req.name.strip(), req.price_cents, req.stock, req.status, now, now),
            )
            pid = cur.lastrowid
            if req.stock != 0:
                conn.execute(
                    """
                    INSERT INTO inventory_logs (product_id, order_id, delta, change_type, note, created_at)
                    VALUES (?, NULL, ?, 'INIT', '管理员新建商品入库', ?)
                    """,
                    (pid, req.stock, now),
                )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    return dict(row)


@app.patch("/api/admin/products/{product_id}/stock")
def adjust_product_stock(
    product_id: int,
    req: AdjustStockRequest,
    _: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    if req.delta == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="库存调整增量不能为 0")
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            prod = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if not prod:
                conn.execute("ROLLBACK;")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="商品不存在")
            new_stock = prod["stock"] + req.delta
            if new_stock < 0:
                conn.execute("ROLLBACK;")
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="调整后库存不能为负数")
            conn.execute(
                "UPDATE products SET stock = ?, updated_at = ? WHERE id = ?",
                (new_stock, now, product_id),
            )
            conn.execute(
                """
                INSERT INTO inventory_logs (product_id, order_id, delta, change_type, note, created_at)
                VALUES (?, NULL, ?, 'ADMIN_ADJUST', ?, ?)
                """,
                (product_id, req.delta, req.note, now),
            )
            conn.execute("COMMIT;")
        except HTTPException:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        updated = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return dict(updated)


# ---------------------------------------------------------------------------
# Cart Endpoints
# ---------------------------------------------------------------------------


def _build_cart_response(conn, user_id: int) -> Dict[str, Any]:
    rows = conn.execute(
        """
        SELECT c.id, c.product_id, c.quantity, p.sku, p.name, p.price_cents, p.stock, p.status
        FROM cart_items c
        JOIN products p ON p.id = c.product_id
        WHERE c.user_id = ?
        ORDER BY c.id ASC
        """,
        (user_id,),
    ).fetchall()
    items = []
    total_cents = 0
    for r in rows:
        item_dict = dict(r)
        subtotal = r["price_cents"] * r["quantity"]
        item_dict["subtotal_cents"] = subtotal
        total_cents += subtotal
        items.append(item_dict)
    return {"items": items, "total_cents": total_cents}


@app.get("/api/cart")
def get_cart(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    with db_session() as conn:
        return _build_cart_response(conn, user["id"])


@app.post("/api/cart/items", status_code=status.HTTP_201_CREATED)
def add_to_cart(req: CartAddRequest, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    bug_mode = get_bug_mode()
    if bug_mode != "BUG-003" and req.quantity <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="加购数量必须大于 0")

    now = utc_now_iso()
    with db_session() as conn:
        prod = conn.execute("SELECT * FROM products WHERE id = ?", (req.product_id,)).fetchone()
        if not prod:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="商品不存在")
        if prod["status"] != "ON_SALE":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="商品已下架，无法加购")

        existing = conn.execute(
            "SELECT id, quantity FROM cart_items WHERE user_id = ? AND product_id = ?",
            (user["id"], req.product_id),
        ).fetchone()
        new_qty = (existing["quantity"] if existing else 0) + req.quantity
        if bug_mode != "BUG-003" and new_qty > prod["stock"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="加购总数超过可用库存")

        if existing:
            conn.execute(
                "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE id = ?",
                (new_qty, now, existing["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO cart_items (user_id, product_id, quantity, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user["id"], req.product_id, new_qty, now, now),
            )
        return _build_cart_response(conn, user["id"])


@app.patch("/api/cart/items/{product_id}")
def update_cart_item(
    product_id: int,
    req: CartUpdateRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    if get_bug_mode() != "BUG-003" and req.quantity <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="商品数量必须大于 0")
    now = utc_now_iso()
    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM cart_items WHERE user_id = ? AND product_id = ?",
            (user["id"], product_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="购物车中无该商品")
        prod = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not prod or prod["status"] != "ON_SALE":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="商品已下架")
        if req.quantity > prod["stock"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="数量超过可用库存")
        conn.execute(
            "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE id = ?",
            (req.quantity, now, existing["id"]),
        )
        return _build_cart_response(conn, user["id"])


@app.delete("/api/cart/items/{product_id}")
def remove_cart_item(product_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    with db_session() as conn:
        cur = conn.execute(
            "DELETE FROM cart_items WHERE user_id = ? AND product_id = ?",
            (user["id"], product_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="购物车中无该商品")
        return _build_cart_response(conn, user["id"])


# ---------------------------------------------------------------------------
# Order Endpoints
# ---------------------------------------------------------------------------


def _fetch_order_detail(conn, order_id: int) -> Dict[str, Any]:
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
    items = conn.execute(
        "SELECT id, product_id, product_name, unit_price_cents, quantity, subtotal_cents "
        "FROM order_items WHERE order_id = ? ORDER BY id ASC",
        (order_id,),
    ).fetchall()
    pay = conn.execute(
        "SELECT id, amount_cents, status, channel, paid_at, updated_at FROM payment_records WHERE order_id = ?",
        (order_id,),
    ).fetchone()
    result = dict(order)
    result["items"] = [dict(it) for it in items]
    result["payment"] = dict(pay) if pay else None
    return result


def _check_order_access(order_row: Any, user: Dict[str, Any]) -> None:
    if get_bug_mode() == "BUG-001":
        return
    if user["role"] != "admin" and order_row["user_id"] != user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问他人订单")


@app.post("/api/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    req: Optional[CreateOrderRequest] = None,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    bug_mode = get_bug_mode()
    idem_key = None if bug_mode == "BUG-006" else (idempotency_key.strip() if idempotency_key else None)
    if idem_key == "":
        idem_key = None

    requested_items = req.items if req else None

    with db_session() as conn:
        if idem_key:
            existing_order = conn.execute(
                "SELECT id FROM orders WHERE user_id = ? AND idempotency_key = ?",
                (user["id"], idem_key),
            ).fetchone()
            if existing_order:
                detail = _fetch_order_detail(conn, existing_order["id"])
                detail["idempotent_replayed"] = True
                return detail

        # Determine source items
        from_cart = requested_items is None
        if from_cart:
            cart_rows = conn.execute(
                "SELECT product_id, quantity FROM cart_items WHERE user_id = ? ORDER BY id ASC",
                (user["id"],),
            ).fetchall()
            order_lines = [(r["product_id"], r["quantity"]) for r in cart_rows]
        else:
            # Merge duplicate product_ids cleanly
            merged: Dict[int, int] = {}
            for item in requested_items or []:
                if bug_mode != "BUG-003" and item.quantity <= 0:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="购买数量必须大于 0")
                merged[item.product_id] = merged.get(item.product_id, 0) + item.quantity
            order_lines = list(merged.items())

        if not order_lines:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="下单商品列表不能为空")

        if bug_mode == "BUG-004":
            # Deliberate TOCTOU anti-pattern: check stock outside atomic write, sleep, then deduct
            snapshots = []
            for pid, qty in order_lines:
                prod = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
                if not prod:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"商品 {pid} 不存在")
                if prod["status"] != "ON_SALE":
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"商品 {prod['name']} 已下架")
                if prod["stock"] < qty:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"商品 {prod['name']} 库存不足")
                snapshots.append((prod, qty))
            time.sleep(0.05)

            now = utc_now_iso()
            total_cents = sum(p["price_cents"] * q for p, q in snapshots)
            order_no = f"ORD{int(time.time() * 1000)}{secrets.token_hex(3).upper()}"
            conn.execute("BEGIN IMMEDIATE;")
            try:
                cur = conn.execute(
                    """
                    INSERT INTO orders (order_no, user_id, status, total_cents, idempotency_key, created_at, updated_at)
                    VALUES (?, ?, 'PENDING', ?, ?, ?, ?)
                    """,
                    (order_no, user["id"], total_cents, idem_key, now, now),
                )
                order_id = cur.lastrowid
                for prod, qty in snapshots:
                    subtotal = prod["price_cents"] * qty
                    conn.execute(
                        """
                        INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, subtotal_cents)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (order_id, prod["id"], prod["name"], prod["price_cents"], qty, subtotal),
                    )
                    conn.execute(
                        "UPDATE products SET stock = MAX(0, stock - ?), updated_at = ? WHERE id = ?",
                        (qty, now, prod["id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO inventory_logs (product_id, order_id, delta, change_type, note, created_at)
                        VALUES (?, ?, ?, 'ORDER_DEDUCT', ?, ?)
                        """,
                        (prod["id"], order_id, -qty, f"订单 {order_no} 扣减库存", now),
                    )
                if from_cart:
                    conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
                conn.execute("COMMIT;")
                return _fetch_order_detail(conn, order_id)
            except Exception:
                conn.execute("ROLLBACK;")
                raise

        now = utc_now_iso()
        order_no = f"ORD{int(time.time() * 1000)}{secrets.token_hex(3).upper()}"
        conn.execute("BEGIN IMMEDIATE;")
        try:
            if idem_key:
                existing_in_tx = conn.execute(
                    "SELECT id FROM orders WHERE user_id = ? AND idempotency_key = ?",
                    (user["id"], idem_key),
                ).fetchone()
                if existing_in_tx:
                    conn.execute("ROLLBACK;")
                    detail = _fetch_order_detail(conn, existing_in_tx["id"])
                    detail["idempotent_replayed"] = True
                    return detail

            snapshots = []
            total_cents = 0
            for pid, qty in order_lines:
                if bug_mode != "BUG-003" and qty <= 0:
                    conn.execute("ROLLBACK;")
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="购买数量必须大于 0")
                prod = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
                if not prod:
                    conn.execute("ROLLBACK;")
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"商品 {pid} 不存在")
                if prod["status"] != "ON_SALE":
                    conn.execute("ROLLBACK;")
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"商品 {prod['name']} 已下架")
                upd = conn.execute(
                    """
                    UPDATE products
                    SET stock = stock - ?, updated_at = ?
                    WHERE id = ? AND stock >= ? AND status = 'ON_SALE'
                    """,
                    (qty, now, pid, qty),
                )
                if upd.rowcount != 1:
                    conn.execute("ROLLBACK;")
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"商品 {prod['name']} 库存不足")
                subtotal = prod["price_cents"] * qty
                total_cents += subtotal
                snapshots.append((prod, qty, subtotal))

            cur = conn.execute(
                """
                INSERT INTO orders (order_no, user_id, status, total_cents, idempotency_key, created_at, updated_at)
                VALUES (?, ?, 'PENDING', ?, ?, ?, ?)
                """,
                (order_no, user["id"], total_cents, idem_key, now, now),
            )
            order_id = cur.lastrowid

            for prod, qty, subtotal in snapshots:
                conn.execute(
                    """
                    INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, subtotal_cents)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (order_id, prod["id"], prod["name"], prod["price_cents"], qty, subtotal),
                )
                conn.execute(
                    """
                    INSERT INTO inventory_logs (product_id, order_id, delta, change_type, note, created_at)
                    VALUES (?, ?, ?, 'ORDER_DEDUCT', ?, ?)
                    """,
                    (prod["id"], order_id, -qty, f"订单 {order_no} 扣减库存", now),
                )

            if from_cart:
                conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
            conn.execute("COMMIT;")
        except HTTPException:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise

        detail = _fetch_order_detail(conn, order_id)
        detail["idempotent_replayed"] = False
        return detail


@app.get("/api/orders")
def list_my_orders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    clauses = ["user_id = ?"]
    params: List[Any] = [user["id"]]
    if status_filter:
        clauses.append("status = ?")
        params.append(status_filter)
    with db_session() as conn:
        rows = conn.execute(
            f"SELECT * FROM orders WHERE {' AND '.join(clauses)} ORDER BY id DESC",
            params,
        ).fetchall()
    return {"items": [dict(r) for r in rows], "total": len(rows)}


@app.get("/api/orders/{order_id}")
def get_order(order_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    with db_session() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
        _check_order_access(order, user)
        return _fetch_order_detail(conn, order_id)


@app.post("/api/orders/{order_id}/pay")
def pay_order(
    order_id: int,
    req: PayOrderRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    bug_mode = get_bug_mode()
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not order:
                conn.execute("ROLLBACK;")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
            _check_order_access(order, user)

            allowed_statuses = ("PENDING", "CANCELLED") if bug_mode == "BUG-005" else ("PENDING",)
            if order["status"] not in allowed_statuses:
                conn.execute("ROLLBACK;")
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"当前订单状态 {order['status']} 不允许支付",
                )
            if req.amount_cents != order["total_cents"]:
                conn.execute("ROLLBACK;")
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="支付金额与订单应付金额不一致")

            conn.execute(
                "UPDATE orders SET status = 'PAID', updated_at = ? WHERE id = ?",
                (now, order_id),
            )
            conn.execute(
                """
                INSERT INTO payment_records (order_id, user_id, amount_cents, status, channel, paid_at, updated_at)
                VALUES (?, ?, ?, 'PAID', ?, ?, ?)
                """,
                (order_id, order["user_id"], req.amount_cents, req.channel, now, now),
            )
            conn.execute("COMMIT;")
        except HTTPException:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return _fetch_order_detail(conn, order_id)


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    bug_mode = get_bug_mode()
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not order:
                conn.execute("ROLLBACK;")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
            _check_order_access(order, user)

            if order["status"] != "PENDING":
                conn.execute("ROLLBACK;")
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"当前订单状态 {order['status']} 不允许取消",
                )

            conn.execute(
                "UPDATE orders SET status = 'CANCELLED', updated_at = ? WHERE id = ?",
                (now, order_id),
            )
            if bug_mode != "BUG-002":
                items = conn.execute(
                    "SELECT product_id, quantity FROM order_items WHERE order_id = ?",
                    (order_id,),
                ).fetchall()
                for it in items:
                    conn.execute(
                        "UPDATE products SET stock = stock + ?, updated_at = ? WHERE id = ?",
                        (it["quantity"], now, it["product_id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO inventory_logs (product_id, order_id, delta, change_type, note, created_at)
                        VALUES (?, ?, ?, 'ORDER_CANCEL_RESTORE', ?, ?)
                        """,
                        (it["product_id"], order_id, it["quantity"], f"订单 {order['order_no']} 取消回滚库存", now),
                    )
            conn.execute("COMMIT;")
        except HTTPException:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return _fetch_order_detail(conn, order_id)


@app.post("/api/orders/{order_id}/refund")
def refund_order(order_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not order:
                conn.execute("ROLLBACK;")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
            _check_order_access(order, user)

            if order["status"] != "PAID":
                conn.execute("ROLLBACK;")
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"当前订单状态 {order['status']} 不允许退款",
                )

            conn.execute(
                "UPDATE orders SET status = 'REFUNDED', updated_at = ? WHERE id = ?",
                (now, order_id),
            )
            conn.execute(
                "UPDATE payment_records SET status = 'REFUNDED', updated_at = ? WHERE order_id = ?",
                (now, order_id),
            )
            items = conn.execute(
                "SELECT product_id, quantity FROM order_items WHERE order_id = ?",
                (order_id,),
            ).fetchall()
            for it in items:
                conn.execute(
                    "UPDATE products SET stock = stock + ?, updated_at = ? WHERE id = ?",
                    (it["quantity"], now, it["product_id"]),
                )
                conn.execute(
                    """
                    INSERT INTO inventory_logs (product_id, order_id, delta, change_type, note, created_at)
                    VALUES (?, ?, ?, 'ORDER_REFUND_RESTORE', ?, ?)
                    """,
                    (it["product_id"], order_id, it["quantity"], f"订单 {order['order_no']} 退款回滚库存", now),
                )
            conn.execute("COMMIT;")
        except HTTPException:
            raise
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return _fetch_order_detail(conn, order_id)
