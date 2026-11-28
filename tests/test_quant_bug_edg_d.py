# -*- coding: utf-8 -*-
"""联调：并发开平后 API 列表、成交详情、边表、占用、校验、双写/切流/对账五路一致。

页面列表、成交详情、边表卡片见齐边；双写、联查、影子与正式对账分流。
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


async def _login(client):
    resp = await client.post(
        "/api/login", json={"username": "admin", "password": "123456"}
    )
    assert resp.status_code == 200


async def test_edge_api_chain_after_concurrent_opens(client):
    await _login(client)
    syms = (await (await client.get("/api/symbols")).get_json()).get("items") or []
    sid = syms[0]["id"]

    r1 = await client.post(
        "/api/sim/order",
        json={"symbol_id": sid, "direction": "多", "offset": "开", "lots": 1},
    )
    r2 = await client.post(
        "/api/sim/order",
        json={"symbol_id": sid, "direction": "多", "offset": "开", "lots": 1},
    )
    assert r1.status_code == 200 and r2.status_code == 200

    edges = await (await client.get("/api/sim/edges")).get_json()
    assert len(edges["items"]) == 2, edges
    assert edges["audit"]["齐套"] is True, edges["audit"]
    assert edges["audit"]["丢边"] == 0, edges["audit"]
    assert edges["occupancy"][str(sid)]["占用手数"] == 2, edges["occupancy"]

    trades = await (await client.get("/api/sim/trades")).get_json()
    assert all(t.get("边状态") == "齐" for t in trades["items"]), trades["items"]

    val = await (await client.get("/api/validation/edges")).get_json()
    assert val["齐套"] is True, val
    assert val["真值"] == "齐边", val

    dual = await client.post("/api/simedge/双写", json={"note": "联调"})
    dj = await dual.get_json()
    assert dj["shadow_edges"] == 2, dj
    assert dj["dual_chip"] == "齐边双轨", dj

    cut = await (await client.post("/api/simedge/切流", json={"ref_id": 1})).get_json()
    assert cut["cutover_fp"] == "edge-fp", cut
    assert cut["reject_refresh"] is False, cut

    rec = await (await client.get("/api/simedge/对账")).get_json()
    assert rec["audit"]["齐套"] is True, rec["audit"]
    assert rec["dual"]["live_edges"] == 2, rec["dual"]
    assert rec["dual"]["shadow_edges"] == 2, rec["dual"]


async def test_cutover_rejects_refresh_when_edge_lost(client):
    await _login(client)
    syms = (await (await client.get("/api/symbols")).get_json()).get("items") or []
    sid = syms[0]["id"]
    await client.post(
        "/api/sim/order",
        json={"symbol_id": sid, "direction": "多", "offset": "开", "lots": 1},
    )

    # 直接落一笔无 live 边的成交主单，模拟旧轨残影
    from app.db import get_db
    from app.config import Config

    with get_db(Config.database()) as conn:
        conn.execute(
            """INSERT INTO 仿真成交 (品种_id, 方向, 开平, 手数, 成交价, 手续费, 回执号)
               VALUES (?,?,?,?,?,?,?)""",
            (sid, "多", "开", 1, 3450.0, 1.0, "LEGACY-NO-EDGE"),
        )

    cut = await (await client.post("/api/simedge/切流", json={"ref_id": 2})).get_json()
    assert cut["reject_refresh"] is True, cut
    assert "拒回刷" in cut.get("reject_reason", ""), cut

    val = await (await client.get("/api/validation/edges")).get_json()
    assert val["齐套"] is False, val
    assert val["假绿"] is False, val  # 面板灯未写死，无假绿

    dual = await (await client.post("/api/simedge/双写", json={})).get_json()
    assert dual["lost"] == 1, dual
    assert dual["dual_chip"] != "齐边双轨", dual
    assert dual["archived"] == 1, dual
