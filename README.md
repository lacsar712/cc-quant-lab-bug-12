# 衡尺盘模拟研究台（cc-quant-lab）

离线量化交易研究产品线，不接真实交易所 API。

## 技术栈

- 后端：Quart + Hypercorn（ASGI）
- 前端：`frontend/` 目录 Vue 3 CDN 单页，Hash 路由，视图模块在 `frontend/js/pages/`
- 端口：**8800**
- 登录：**admin** / **123456**（Cookie：`hengchi_session`）

## 主链

1. 装载品种与 K 线样本  
2. 登记策略参数匣  
3. 跑回测批（权益点入库）  
4. 仿真开平仓  
5. 风控尺拦截超额  
6. 盈亏日结  

## 成交边契约（quant-bug-12-并发丢边）

- 成交边与成交主单**同生**：一笔成交落一个 `成交边(轨道=live)`，同事务提交；并发开平由 `BEGIN IMMEDIATE` 顶边锁串行，互不覆盖。
- 占用改读**含边集**：占用手数 = 未平 live 开边手数，风控锁内重读。
- 校验只认 live 齐边集；影轨（`轨道=shadow`）单列，不并入齐套；真值与面板灯分列，禁止同册。
- 面板灯不得默认点亮；有丢边则切流**拒回刷**，无边主单沉归档只读。
- 相关接口：`GET /api/sim/edges`、`GET /api/sim/edges/audit`、`GET /api/validation/edges`、`POST /api/simedge/双写`、`POST /api/simedge/切流`、`GET /api/simedge/对账`。
- 回归：`tests/test_quant_bug_edg_{a,b,c,d}.py`（甲：并发双开丢边；乙：无边影假绿；丙：开平互盖；丁：双写/切流/对账联调）。

## 本地运行

```bash
cd backend
pip install -r requirements.txt
hypercorn app.main:app --bind 0.0.0.0:8800
```

浏览器打开 http://127.0.0.1:8800/login

## Docker

```bash
docker compose up --build
```

## 测试

```bash
cd backend
pip install -r requirements.txt
pytest ../tests -q
```