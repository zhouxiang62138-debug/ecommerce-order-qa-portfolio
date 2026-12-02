# 电商订单与库存管理系统 · 测试用例清单 (`02_test_cases`)

> 共计 70 条测试用例，与 `tests/` 自动化用例及 `reports/summary.json` 一一对应。

| 序号 | 测试模块 | 用例名称 | 测试说明 | 标签 | 结果 |
| --- | --- | --- | --- | --- | --- |
| 1 | 用户认证与鉴权 | `test_auth_001_register_new_buyer_success` | TC-AUTH-001: 合法用户名与密码注册新买家成功。 | smoke | PASSED |
| 2 | 用户认证与鉴权 | `test_auth_002_to_005_register_invalid_inputs[TC-AUTH-002]` | TC-AUTH-002~005: 注册参数边界与重复用户名校验。 | regression | PASSED |
| 3 | 用户认证与鉴权 | `test_auth_002_to_005_register_invalid_inputs[TC-AUTH-003]` | TC-AUTH-002~005: 注册参数边界与重复用户名校验。 | regression | PASSED |
| 4 | 用户认证与鉴权 | `test_auth_002_to_005_register_invalid_inputs[TC-AUTH-004]` | TC-AUTH-002~005: 注册参数边界与重复用户名校验。 | regression | PASSED |
| 5 | 用户认证与鉴权 | `test_auth_002_to_005_register_invalid_inputs[TC-AUTH-005]` | TC-AUTH-002~005: 注册参数边界与重复用户名校验。 | regression | PASSED |
| 6 | 用户认证与鉴权 | `test_auth_006_login_success_and_fetch_profile` | TC-AUTH-006: 正确凭据登录返回 Bearer Token 且可读取当前用户信息。 | smoke | PASSED |
| 7 | 用户认证与鉴权 | `test_auth_007_to_008_login_invalid_credentials[TC-AUTH-007]` | TC-AUTH-007~008: 错误密码与不存在用户名登录被拒绝。 | regression | PASSED |
| 8 | 用户认证与鉴权 | `test_auth_007_to_008_login_invalid_credentials[TC-AUTH-008]` | TC-AUTH-007~008: 错误密码与不存在用户名登录被拒绝。 | regression | PASSED |
| 9 | 用户认证与鉴权 | `test_auth_009_me_without_token_returns_401` | TC-AUTH-009: 未携带 Token 访问受保护接口返回 401。 | security | PASSED |
| 10 | 用户认证与鉴权 | `test_auth_010_me_with_tampered_token_returns_401` | TC-AUTH-010: 携带篡改签名 Token 访问接口返回 401。 | security | PASSED |
| 11 | 用户认证与鉴权 | `test_auth_011_register_then_login_immediately` | TC-AUTH-011: 新注册用户立即可用该密码登录成功。 | security | PASSED |
| 12 | 用户认证与鉴权 | `test_auth_012_health_endpoint` | TC-AUTH-012: 健康检查接口正常返回服务状态。 | smoke | PASSED |
| 13 | 商品管理与购物车 | `test_prod_001_list_all_products` | TC-PROD-001: 查询商品列表默认返回预置 4 个商品。 | smoke | PASSED |
| 14 | 商品管理与购物车 | `test_prod_002_filter_products_by_status_and_keyword` | TC-PROD-002: 按在售状态与关键词过滤商品准确。 | regression | PASSED |
| 15 | 商品管理与购物车 | `test_prod_003_get_product_detail_and_not_found` | TC-PROD-003: 查询存在的商品返回 200，不存在商品返回 404。 | regression | PASSED |
| 16 | 商品管理与购物车 | `test_prod_004_buyer_cannot_create_product_or_adjust_stock` | TC-PROD-004: 普通买家调用管理员新建商品及改库存接口返回 403。 | security | PASSED |
| 17 | 商品管理与购物车 | `test_prod_005_admin_create_product_and_duplicate_sku` | TC-PROD-005: 管理员新建商品成功，重复 SKU 返回 409。 | regression | PASSED |
| 18 | 商品管理与购物车 | `test_prod_006_admin_adjust_stock_success_and_negative_guard` | TC-PROD-006: 管理员加减库存成功，扣减至负库存返回 400。 | regression | PASSED |
| 19 | 商品管理与购物车 | `test_prod_007_pagination_bounds` | TC-PROD-007: 分页参数按 page 和 page_size 正确切片。 | regression | PASSED |
| 20 | 商品管理与购物车 | `test_cart_001_add_and_accumulate_quantity` | TC-CART-001: 同商品多次加购数量累加且小计/总价计算精确。 | smoke | PASSED |
| 21 | 商品管理与购物车 | `test_cart_002_accumulate_over_stock_rejected` | TC-CART-002: 累加加购超过可用库存时应被拦截。 | regression | PASSED |
| 22 | 商品管理与购物车 | `test_cart_003_to_007_add_invalid_inputs[TC-CART-003]` | TC-CART-003~007: 加购数量 <=0、不存在、下架、超库存边界拦截。 | regression | PASSED |
| 23 | 商品管理与购物车 | `test_cart_003_to_007_add_invalid_inputs[TC-CART-004]` | TC-CART-003~007: 加购数量 <=0、不存在、下架、超库存边界拦截。 | regression | PASSED |
| 24 | 商品管理与购物车 | `test_cart_003_to_007_add_invalid_inputs[TC-CART-005]` | TC-CART-003~007: 加购数量 <=0、不存在、下架、超库存边界拦截。 | regression | PASSED |
| 25 | 商品管理与购物车 | `test_cart_003_to_007_add_invalid_inputs[TC-CART-006]` | TC-CART-003~007: 加购数量 <=0、不存在、下架、超库存边界拦截。 | regression | PASSED |
| 26 | 商品管理与购物车 | `test_cart_003_to_007_add_invalid_inputs[TC-CART-007]` | TC-CART-003~007: 加购数量 <=0、不存在、下架、超库存边界拦截。 | regression | PASSED |
| 27 | 商品管理与购物车 | `test_cart_008_update_and_delete_cart_item` | TC-CART-008: 修改购物车商品数量与删除条目正常生效。 | regression | PASSED |
| 28 | 商品管理与购物车 | `test_cart_009_update_missing_or_zero_quantity_rejected` | TC-CART-009: 修改不存在条目返回 404，修改数量 <=0 返回 400。 | regression | PASSED |
| 29 | 商品管理与购物车 | `test_cart_010_delete_missing_cart_item_returns_404` | TC-CART-010: 删除购物车不存在的商品返回 404。 | regression | PASSED |
| 30 | 商品管理与购物车 | `test_cart_011_cart_isolated_between_users` | TC-CART-011: 不同用户的购物车数据相互隔离。 | security | PASSED |
| 31 | 订单生命周期与状态机 | `test_ord_001_cart_checkout_clears_cart_and_deducts_stock` | TC-ORD-001: 从购物车下单成功，扣减库存并清空购物车。 | smoke | PASSED |
| 32 | 订单生命周期与状态机 | `test_ord_002_direct_order_pay_and_refund_full_lifecycle` | TC-ORD-002: 直接下单 -> 支付 -> 退款全链路状态与库存校验。 | smoke | PASSED |
| 33 | 订单生命周期与状态机 | `test_ord_003_direct_order_merges_duplicate_product_lines` | TC-ORD-003: 请求体含重复商品 ID 时正确合并数量并校验总库存。 | regression | PASSED |
| 34 | 订单生命周期与状态机 | `test_ord_004_to_009_create_order_invalid_inputs[TC-ORD-004]` | TC-ORD-004~009: 下单空列表、0/负数量、下架商品、超库存及不存在商品拦截。 | regression | PASSED |
| 35 | 订单生命周期与状态机 | `test_ord_004_to_009_create_order_invalid_inputs[TC-ORD-005]` | TC-ORD-004~009: 下单空列表、0/负数量、下架商品、超库存及不存在商品拦截。 | regression | PASSED |
| 36 | 订单生命周期与状态机 | `test_ord_004_to_009_create_order_invalid_inputs[TC-ORD-006]` | TC-ORD-004~009: 下单空列表、0/负数量、下架商品、超库存及不存在商品拦截。 | regression | PASSED |
| 37 | 订单生命周期与状态机 | `test_ord_004_to_009_create_order_invalid_inputs[TC-ORD-007]` | TC-ORD-004~009: 下单空列表、0/负数量、下架商品、超库存及不存在商品拦截。 | regression | PASSED |
| 38 | 订单生命周期与状态机 | `test_ord_004_to_009_create_order_invalid_inputs[TC-ORD-008]` | TC-ORD-004~009: 下单空列表、0/负数量、下架商品、超库存及不存在商品拦截。 | regression | PASSED |
| 39 | 订单生命周期与状态机 | `test_ord_004_to_009_create_order_invalid_inputs[TC-ORD-009]` | TC-ORD-004~009: 下单空列表、0/负数量、下架商品、超库存及不存在商品拦截。 | regression | PASSED |
| 40 | 订单生命周期与状态机 | `test_ord_010_empty_cart_checkout_rejected` | TC-ORD-010: 空购物车直接结算下单返回 400。 | regression | PASSED |
| 41 | 订单生命周期与状态机 | `test_ord_011_cancel_pending_order_restores_stock_and_logs` | TC-ORD-011: 取消待支付订单后状态变为 CANCELLED，库存与流水均正确回滚。 | regression | PASSED |
| 42 | 订单生命周期与状态机 | `test_ord_012_pay_wrong_amount_rejected` | TC-ORD-012: 支付金额小于或大于应付金额时返回 400 且订单保持 PENDING。 | regression | PASSED |
| 43 | 订单生命周期与状态机 | `test_ord_013_repeat_pay_rejected` | TC-ORD-013: 已支付订单重复支付返回 409。 | regression | PASSED |
| 44 | 订单生命周期与状态机 | `test_ord_014_cancel_paid_or_already_cancelled_order_rejected` | TC-ORD-014: 已支付或已取消订单不可再次取消。 | regression | PASSED |
| 45 | 订单生命周期与状态机 | `test_ord_015_refund_pending_or_cancelled_or_already_refunded_rejected` | TC-ORD-015: 待支付、已取消、已退款订单再次退款均返回 409。 | regression | PASSED |
| 46 | 订单生命周期与状态机 | `test_ord_016_list_orders_filtered_by_status` | TC-ORD-016: 按订单状态筛选个人订单列表准确。 | regression | PASSED |
| 47 | 订单生命周期与状态机 | `test_ord_017_get_nonexistent_order_returns_404` | TC-ORD-017: 查询不存在订单返回 404。 | regression | PASSED |
| 48 | 订单生命周期与状态机 | `test_ord_018_order_rollback_atomicity_when_second_item_insufficient` | TC-ORD-018: 多商品下单时若第二件库存不足，整单回滚且第一件库存不扣减。 | regression | PASSED |
| 49 | 安全越权与幂等性 | `test_sec_001_bob_cannot_read_alice_order` | TC-SEC-001: 买家 bob 越权查看 alice 订单详情返回 403。 | security | PASSED |
| 50 | 安全越权与幂等性 | `test_sec_002_bob_cannot_pay_alice_order` | TC-SEC-002: 买家 bob 越权支付 alice 订单返回 403。 | security | PASSED |
| 51 | 安全越权与幂等性 | `test_sec_003_bob_cannot_cancel_alice_order` | TC-SEC-003: 买家 bob 越权取消 alice 订单返回 403。 | security | PASSED |
| 52 | 安全越权与幂等性 | `test_sec_004_bob_cannot_refund_alice_order` | TC-SEC-004: 买家 bob 越权退款 alice 已支付订单返回 403。 | security | PASSED |
| 53 | 安全越权与幂等性 | `test_sec_005_admin_can_inspect_buyer_order` | TC-SEC-005: 管理员账号可合法查阅任意买家订单详情。 | security | PASSED |
| 54 | 安全越权与幂等性 | `test_sec_006_anonymous_cannot_access_cart_or_orders` | TC-SEC-006: 未登录匿名请求访问购物车或订单接口返回 401。 | security | PASSED |
| 55 | 安全越权与幂等性 | `test_sec_007_idempotency_key_prevents_duplicate_order_and_deduction` | TC-SEC-007: 相同用户携带相同 Idempotency-Key 重试下单只扣一次库存且返回同一订单。 | security | PASSED |
| 56 | 安全越权与幂等性 | `test_sec_008_same_idempotency_key_isolated_across_different_users` | TC-SEC-008: 不同用户使用相同的 Idempotency-Key 互不冲突。 | security | PASSED |
| 57 | 并发防超卖与SQL对账 | `test_con_001_concurrent_flash_sale_prevents_overselling` | TC-CON-001: 10 线程并发抢购库存为 1 的限量商品，仅 1 笔成功，库存归零且无超卖。 | concurrency | PASSED |
| 58 | 并发防超卖与SQL对账 | `test_con_002_concurrent_multi_buyer_partial_stock_exact_accounting` | TC-CON-002: 8 个线程并发各购买 2 件（总库存 10 件），最多 5 笔成功且最终库存为 0。 | concurrency | PASSED |
| 59 | 并发防超卖与SQL对账 | `test_con_003_sql_check_01_order_total_matches_items` | TC-CON-003: 执行 SQL CHECK-01 验证订单主表总金额与明细汇总一致。 | consistency | PASSED |
| 60 | 并发防超卖与SQL对账 | `test_con_004_sql_check_02_no_negative_stock` | TC-CON-004: 执行 SQL CHECK-02 验证全库无任何负库存记录。 | consistency | PASSED |
| 61 | 并发防超卖与SQL对账 | `test_con_005_sql_check_03_stock_matches_inventory_logs_sum` | TC-CON-005: 经下单、取消、退款与管理员补货组合操作后，SQL CHECK-03 库存与流水汇总完全一致。 | consistency | PASSED |
| 62 | 并发防超卖与SQL对账 | `test_con_006_sql_check_04_payment_records_consistent` | TC-CON-006: 执行 SQL CHECK-04 验证已支付和已退款订单的支付流水金额与状态一致。 | consistency | PASSED |
| 63 | 并发防超卖与SQL对账 | `test_con_007_sql_check_05_no_duplicate_idempotency_orders` | TC-CON-007: 执行 SQL CHECK-05 验证无同用户同幂等键重复订单。 | consistency | PASSED |
| 64 | 并发防超卖与SQL对账 | `test_con_008_full_6_sql_checks_pass_after_mixed_workload` | TC-CON-008: 混合业务场景结束后执行全部 6 项 SQL 一致性校验均返回 0 异常行。 | consistency | PASSED |
| 65 | 归档缺陷定向回归 | `test_bug_001_regression_cross_user_order_access_blocked` | TC-BUG-001: 回归验证非订单本人访问 GET /api/orders/{id} 返回 403（BUG_MODE=BUG-001 可复现）。 | bug_regression | PASSED |
| 66 | 归档缺陷定向回归 | `test_bug_002_regression_cancel_order_restores_stock_and_sql_check` | TC-BUG-002: 回归验证取消订单后库存与流水均恢复一致（BUG_MODE=BUG-002 可复现）。 | bug_regression | PASSED |
| 67 | 归档缺陷定向回归 | `test_bug_003_regression_zero_and_negative_quantity_rejected` | TC-BUG-003: 回归验证加购与下单数量 <= 0 返回 400（BUG_MODE=BUG-003 可复现）。 | bug_regression | PASSED |
| 68 | 归档缺陷定向回归 | `test_bug_004_regression_concurrent_last_item_no_oversell` | TC-BUG-004: 回归验证并发抢购最后 1 件库存不会产生超卖订单（BUG_MODE=BUG-004 可复现）。 | bug_regression | PASSED |
| 69 | 归档缺陷定向回归 | `test_bug_005_regression_cancelled_order_cannot_be_paid` | TC-BUG-005: 回归验证已取消订单再发起支付被拒绝返回 409（BUG_MODE=BUG-005 可复现）。 | bug_regression | PASSED |
| 70 | 归档缺陷定向回归 | `test_bug_006_regression_idempotency_key_blocks_duplicate_orders` | TC-BUG-006: 回归验证相同 Idempotency-Key 重复下单仅创建 1 笔订单（BUG_MODE=BUG-006 可复现）。 | bug_regression | PASSED |
