"""SQLite persistence, schema initialization, and deterministic seed data."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from sut.auth import hash_password

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sut_data.db")

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'buyer' CHECK (role IN ('buyer', 'admin')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0),
    status TEXT NOT NULL DEFAULT 'ON_SALE' CHECK (status IN ('ON_SALE', 'OFF_SALE')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cart_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, product_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'PAID', 'CANCELLED', 'REFUNDED')),
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    idempotency_key TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_user_idempotency
    ON orders(user_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    product_name TEXT NOT NULL,
    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    subtotal_cents INTEGER NOT NULL CHECK (subtotal_cents >= 0),
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS inventory_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    order_id INTEGER,
    delta INTEGER NOT NULL,
    change_type TEXT NOT NULL CHECK (
        change_type IN (
            'INIT',
            'ADMIN_ADJUST',
            'ORDER_DEDUCT',
            'ORDER_CANCEL_RESTORE',
            'ORDER_REFUND_RESTORE'
        )
    ),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS payment_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
    status TEXT NOT NULL CHECK (status IN ('PAID', 'REFUNDED')),
    channel TEXT NOT NULL DEFAULT 'MOCK_PAY',
    paid_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_db_path() -> str:
    return os.environ.get("DB_PATH") or DEFAULT_DB_PATH


def open_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    conn = sqlite3.connect(path, timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def db_session(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    conn = open_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    path = db_path or get_db_path()
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with db_session(path) as conn:
        conn.executescript(SCHEMA_SQL)


def seed_data(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()
    users = [
        ("admin", hash_password("Admin@123"), "admin", now),
        ("alice", hash_password("Alice@123"), "buyer", now),
        ("bob", hash_password("Bob@123"), "buyer", now),
    ]
    conn.executemany(
        "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
        users,
    )

    products = [
        ("SKU-1001", "无线机械键盘", 29900, 50, "ON_SALE", now, now),
        ("SKU-1002", "27寸4K显示器", 189900, 10, "ON_SALE", now, now),
        ("SKU-1003", "限量版测试盲盒", 9900, 1, "ON_SALE", now, now),
        ("SKU-1004", "已下架旧款鼠标", 5900, 20, "OFF_SALE", now, now),
    ]
    for sku, name, price_cents, stock, status, created_at, updated_at in products:
        cur = conn.execute(
            """
            INSERT INTO products (sku, name, price_cents, stock, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (sku, name, price_cents, stock, status, created_at, updated_at),
        )
        product_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO inventory_logs (product_id, order_id, delta, change_type, note, created_at)
            VALUES (?, NULL, ?, 'INIT', '初始库存入库', ?)
            """,
            (product_id, stock, now),
        )


def reset_and_seed(db_path: str | None = None) -> None:
    path = db_path or get_db_path()
    init_db(path)
    with db_session(path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute("DELETE FROM payment_records;")
            conn.execute("DELETE FROM inventory_logs;")
            conn.execute("DELETE FROM order_items;")
            conn.execute("DELETE FROM orders;")
            conn.execute("DELETE FROM cart_items;")
            conn.execute("DELETE FROM products;")
            conn.execute("DELETE FROM users;")
            conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN "
                "('users','products','cart_items','orders','order_items','inventory_logs','payment_records');"
            )
            seed_data(conn)
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


def ensure_seeded(db_path: str | None = None) -> None:
    path = db_path or get_db_path()
    init_db(path)
    with db_session(path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        if row["cnt"] == 0:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                row2 = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
                if row2["cnt"] == 0:
                    seed_data(conn)
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
