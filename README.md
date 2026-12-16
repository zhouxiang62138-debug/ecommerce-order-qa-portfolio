# 电商订单与库存管理系统 · 全流程软件测试作品集

## 如何解释项目结果

设计 70 条结构化用例，补充下架商品下单、重复取消两条回归，合计 72 条自动化测试。Postman 集合有 22 个请求、25 个 pm.test 测试块。在 SQLite 上执行 6 组 SQL 对账，复测 6 类预置故障。

演示时说明 BUG_MODE 用于复现预置异常。MySQL 连接层执行情况待核，当前按 SQLite 报告说明。

[![Ecommerce Order QA CI](https://github.com/zhouxiang62138-debug/ecommerce-order-qa-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/zhouxiang62138-debug/ecommerce-order-qa-portfolio/actions/workflows/ci.yml)

本项目是一套本地可一键启动运行的**软件测试工程作品集**，围绕电商核心链路「用户鉴权 → 商品与库存 → 购物车 → 下单 → 支付 / 取消 / 退款 → 数据库一致性对账」构建完整测试体系，涵盖测试计划、70 条结构化测试用例（另有两条自动化边界回归）、Postman 接口集合、Python (`pytest` + `requests` + `PyYAML`) 数据驱动自动化测试、多线程并发防超卖验证、6 项 SQL 账实对账、6 份标准缺陷报告及 GitHub Actions 持续集成。

---

## 目录结构

```text
ecommerce-order-qa-portfolio/
├── .github/workflows/ci.yml              # GitHub Actions CI 工作流（自动运行 pytest 并上传报告）
├── docs/
│   ├── 01_test_plan.md                   # 测试计划（范围、策略、准入准出标准）
│   ├── 02_test_cases.csv                 # 70 条结构化测试用例（UTF-8 BOM，Excel 可直接打开）
│   ├── 02_test_cases.md                  # 测试用例 Markdown 版
│   └── 03_bug_reports.md                 # 6 份标准缺陷报告（含复现命令、SQL 证据与回归用例）
├── postman/
│   ├── ecommerce_order_api.postman_collection.json   # 22 个接口请求 + 25 个 pm.test 测试块
│   └── local.postman_environment.json                # 本地环境变量配置
├── reports/
│   ├── test_report.html                  # 自动化测试中文可视化报告（pytest 运行后自动生成）
│   └── summary.json                      # 结构化测试结果摘要
├── sql/
│   └── data_consistency_checks.sql       # 6 组兼容 SQLite / MySQL 8.0 的数据一致性对账 SQL
├── sut/
│   ├── app.py                            # FastAPI 被测系统（含可选 BUG_MODE 缺陷复现开关）
│   ├── auth.py                           # PBKDF2-SHA256 密码哈希与 HMAC-SHA256 Token 鉴权
│   ├── db.py                             # SQLite 持久化、WAL 并发配置与固定种子数据
│   └── schema_mysql.sql                  # MySQL 8.0 兼容建表脚本
├── test_data/
│   ├── auth_cases.yaml                   # 认证异常参数测试数据
│   ├── cart_cases.yaml                   # 购物车边界测试数据
│   └── order_cases.yaml                  # 下单异常场景测试数据
├── tests/
│   ├── client.py                         # ApiClient 接口请求封装
│   ├── conftest.py                       # 自动拉起被测服务、数据重置夹具与 HTML/JSON 报告钩子
│   ├── db_helper.py                      # SQLite 查询与 SQL 对账执行器
│   ├── test_01_auth.py                   # 认证与鉴权测试（12 条）
│   ├── test_02_products_and_cart.py      # 商品与购物车边界测试（18 条）
│   ├── test_03_order_lifecycle.py        # 订单全生命周期与状态机测试（20 条）
│   ├── test_04_security_and_idempotency.py # 越权访问控制与幂等性测试（8 条）
│   ├── test_05_concurrency_and_consistency.py # 多线程并发防超卖与 6 项 SQL 对账（8 条）
│   └── test_06_bug_regression.py         # 6 项归档缺陷定向回归测试（6 条）
├── pytest.ini
└── requirements.txt
```

---

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 运行全量自动化测试（自动拉起本地被测服务并生成报告）

```bash
pytest -v
```

运行完成后将自动生成：
- 可视化报告：`reports/test_report.html`
- 结构化摘要：`reports/summary.json`

### 3. 按测试类型运行

```bash
pytest -m smoke -v          # 核心冒烟用例
pytest -m security -v       # 鉴权、越权与幂等性用例
pytest -m concurrency -v    # 多线程并发防超卖用例
pytest -m consistency -v    # 6 项 SQL 数据一致性校验
pytest -m bug_regression -v # 缺陷回归用例
```

### 4. 手工启动被测服务（配合 Swagger /docs 或 Postman 调试）

```bash
# Windows PowerShell
$env:ENABLE_TEST_HOOKS="1"
uvicorn sut.app:app --host 127.0.0.1 --port 8000 --reload

# Linux / macOS
ENABLE_TEST_HOOKS=1 uvicorn sut.app:app --host 127.0.0.1 --port 8000 --reload
```

启动后可访问 `http://127.0.0.1:8000/docs` 查看全部接口文档，或将 `postman/` 目录下的集合与环境文件导入 Postman 运行。

---

## 缺陷复现演示（`BUG_MODE`）

被测系统内置 6 个典型业务缺陷复现开关（默认全部关闭，全量测试 72/72 通过）。指定环境变量 `BUG_MODE` 即可单独复现对应缺陷并观察回归用例报错：

| 缺陷编号 | 缺陷描述 | 复现命令（Linux/macOS） | 对应回归用例 |
| --- | --- | --- | --- |
| `BUG-001` | 订单详情/操作缺少归属校验导致水平越权 | `BUG_MODE=BUG-001 pytest tests/test_06_bug_regression.py -k test_bug_001` | `TC-BUG-001` |
| `BUG-002` | 取消待支付订单未回滚库存与流水 | `BUG_MODE=BUG-002 pytest tests/test_06_bug_regression.py -k test_bug_002` | `TC-BUG-002` |
| `BUG-003` | 加购/下单未拦截数量 `<= 0` | `BUG_MODE=BUG-003 pytest tests/test_06_bug_regression.py -k test_bug_003` | `TC-BUG-003` |
| `BUG-004` | 高并发抢购出现 TOCTOU 并发超卖 | `BUG_MODE=BUG-004 pytest tests/test_06_bug_regression.py -k test_bug_004` | `TC-BUG-004` |
| `BUG-005` | 已取消订单仍可发起支付 | `BUG_MODE=BUG-005 pytest tests/test_06_bug_regression.py -k test_bug_005` | `TC-BUG-005` |
| `BUG-006` | 忽略 `Idempotency-Key` 导致重复扣库存 | `BUG_MODE=BUG-006 pytest tests/test_06_bug_regression.py -k test_bug_006` | `TC-BUG-006` |

> Windows PowerShell 复现示例：`$env:BUG_MODE="BUG-001"; pytest tests/test_06_bug_regression.py -k test_bug_001; Remove-Item Env:BUG_MODE`

---

## 数据库与 SQL 一致性对账

`sql/data_consistency_checks.sql` 包含 6 组同时兼容 **SQLite 3** 与 **MySQL 8.0** 的对账 SQL（均预期返回 0 异常行）：
1. `CHECK-01`：订单主表 `total_cents` 与明细表 `SUM(subtotal_cents)` 一致性校验
2. `CHECK-02`：商品库存负值校验
3. `CHECK-03`：商品当前库存与 `inventory_logs` 流水累计值一致性校验
4. `CHECK-04`：已支付/已退款订单与 `payment_records` 金额及状态一致性校验
5. `CHECK-05`：同用户同 `idempotency_key` 重复下单校验
6. `CHECK-06`：已取消/已退款订单库存回滚流水完整性校验

默认测试使用内置 SQLite 零配置运行；如需迁移至 MySQL 8.0，可执行 `sut/schema_mysql.sql` 建表并直接复用同套对账 SQL。
