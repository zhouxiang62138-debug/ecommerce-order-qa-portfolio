# 电商订单与库存管理系统 · 缺陷报告集 (`03_bug_reports`)

> 说明：以下 6 份缺陷均基于被测系统真实业务风险设计并配有复现开关（`BUG_MODE=BUG-001` ~ `BUG-006`）及对应自动化回归用例（`tests/test_06_bug_regression.py`）。

---

## BUG-001：订单详情与操作接口缺少归属校验，存在水平越权（IDOR）风险
- **严重程度**：Critical（严重） ｜ **优先级**：P0 ｜ **状态**：已修复并回归通过
- **复现命令**：`BUG_MODE=BUG-001 pytest tests/test_06_bug_regression.py -k test_bug_001`
- **前置条件**：买家 `alice`（`user_id=2`）创建一笔订单 `order_id=1`；买家 `bob`（`user_id=3`）已登录并持有合法 Token。
- **复现步骤**：
  1. 使用 `bob` 的 Bearer Token 请求 `GET /api/orders/1`。
  2. 同理尝试使用 `bob` 的 Token 请求 `POST /api/orders/1/cancel`。
- **实际结果（缺陷态）**：接口返回 `200 OK`，直接泄露 `alice` 的订单明细、金额及支付记录，并允许他人取消订单。
- **预期结果**：非订单本人且非管理员角色访问他人订单时，返回 `403 Forbidden（无权访问他人订单）`。
- **原因定位与修复**：`sut/app.py` 中 `_check_order_access()` 需强制校验 `user["role"] != "admin" and order_row["user_id"] != user["id"]`。
- **回归用例**：`TC-BUG-001`、`TC-SEC-001` ~ `TC-SEC-004`。

---

## BUG-002：取消待支付订单后未回滚商品库存及库存流水
- **严重程度**：High（高） ｜ **优先级**：P0 ｜ **状态**：已修复并回归通过
- **复现命令**：`BUG_MODE=BUG-002 pytest tests/test_06_bug_regression.py -k test_bug_002`
- **前置条件**：商品 `SKU-1001` 初始库存为 `50`。
- **复现步骤**：
  1. `alice` 下单购买 `5` 件 `SKU-1001`，查询库存为 `45`。
  2. 调用 `POST /api/orders/{id}/cancel` 取消该订单。
  3. 查询 `GET /api/products/1` 并执行 `sql/data_consistency_checks.sql`。
- **实际结果（缺陷态）**：订单状态变为 `CANCELLED`，但商品库存仍为 `45`（未回滚至 `50`），且 SQL `CHECK-06` 检出该取消订单缺失 `ORDER_CANCEL_RESTORE` 流水。
- **预期结果**：同一事务内将 `products.stock` 加回 `5`（恢复为 `50`），并写入 `delta = +5`、`change_type = 'ORDER_CANCEL_RESTORE'` 的库存流水。
- **回归用例**：`TC-BUG-002`、`TC-ORD-011`、`TC-CON-005`。

---

## BUG-003：加购与下单接口未拦截数量 `<= 0` 的非法参数
- **严重程度**：High（高） ｜ **优先级**：P1 ｜ **状态**：已修复并回归通过
- **复现命令**：`BUG_MODE=BUG-003 pytest tests/test_06_bug_regression.py -k test_bug_003`
- **复现步骤**：
  1. 请求 `POST /api/cart/items`，传入 `{"product_id": 1, "quantity": 0}` 或 `quantity: -3`。
  2. 请求 `POST /api/orders`，传入 `{"items": [{"product_id": 1, "quantity": -1}]}`。
- **实际结果（缺陷态）**：接口层未做入参校验，请求直接穿透至数据库 `CHECK (quantity > 0)` 约束触发 `500 Internal Server Error`。
- **预期结果**：接口层前置拦截并返回 `400 Bad Request（购买/加购数量必须大于 0）`。
- **回归用例**：`TC-BUG-003`、`TC-CART-003`、`TC-CART-004`、`TC-ORD-005`、`TC-ORD-006`。

---

## BUG-004：高并发抢购稀缺库存商品出现 TOCTOU 并发超卖
- **严重程度**：Critical（严重） ｜ **优先级**：P0 ｜ **状态**：已修复并回归通过
- **复现命令**：`BUG_MODE=BUG-004 pytest tests/test_06_bug_regression.py -k test_bug_004`
- **前置条件**：商品 `SKU-1003` 当前库存为 `1`。
- **复现步骤**：
  1. 使用 4 个并发线程同时调用 `POST /api/orders` 抢购 `1` 件 `SKU-1003`。
  2. 统计返回 `201` 的订单数与数据库 `orders` / `inventory_logs` 记录。
- **实际结果（缺陷态）**：旧实现先 `SELECT stock` 判断有货再延迟扣减，导致多个线程同时通过检查并创建出多笔 `201` 订单（库存为 1 却卖出多单），SQL `CHECK-03` 检出账实不符。
- **预期结果**：使用 `BEGIN IMMEDIATE` 事务配合原子条件更新 `WHERE id = ? AND stock >= ? AND status = 'ON_SALE'` 并校验 `rowcount == 1`，仅 1 笔返回 `201`，其余并发请求返回 `409 Conflict`。
- **回归用例**：`TC-BUG-004`、`TC-CON-001`、`TC-CON-002`。

---

## BUG-005：订单状态机校验缺失，已取消订单仍可支付成功
- **严重程度**：High（高） ｜ **优先级**：P0 ｜ **状态**：已修复并回归通过
- **复现命令**：`BUG_MODE=BUG-005 pytest tests/test_06_bug_regression.py -k test_bug_005`
- **复现步骤**：
  1. 创建一笔订单并调用 `POST /api/orders/{id}/cancel` 将其取消（状态 `CANCELLED`，库存已回滚）。
  2. 对该已取消订单再次调用 `POST /api/orders/{id}/pay`。
- **实际结果（缺陷态）**：支付接口未限定前置状态必须为 `PENDING`，导致 `CANCELLED` 订单被错误更新为 `PAID`（已回滚库存但收款成功）。
- **预期结果**：仅允许 `PENDING` 状态订单发起支付；对 `CANCELLED` 订单返回 `409 Conflict`。
- **回归用例**：`TC-BUG-005`、`TC-ORD-013` ~ `TC-ORD-015`。

---

## BUG-006：下单接口忽略 `Idempotency-Key`，网络重试导致重复建单与多扣库存
- **严重程度**：High（高） ｜ **优先级**：P1 ｜ **状态**：已修复并回归通过
- **复现命令**：`BUG_MODE=BUG-006 pytest tests/test_06_bug_regression.py -k test_bug_006`
- **复现步骤**：
  1. 携带请求头 `Idempotency-Key: bug006-idem-check` 调用 `POST /api/orders` 购买 1 件商品。
  2. 模拟客户端超时重发，携带完全相同的 `Idempotency-Key` 再次调用 `POST /api/orders`。
- **实际结果（缺陷态）**：服务端生成两笔不同 `order_id` 的订单，商品库存被重复扣减两次。
- **预期结果**：通过数据库 `(user_id, idempotency_key)` 唯一索引及事务内幂等查重，第二次请求直接返回首次订单详情（`idempotent_replayed: true`），库存仅扣减一次。
- **回归用例**：`TC-BUG-006`、`TC-SEC-007`、`TC-SEC-008`、`TC-CON-007`。
