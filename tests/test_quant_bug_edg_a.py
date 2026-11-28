# -*- coding: utf-8 -*-
"""失败测甲：并发双开必须落两条成交边；缺一即红。

复现夹具键：并发双开（同一品种两笔开仓请求同时顶边锁）。
成交边与主单同生——一笔成交一条边，占用与成交必须对齐。
"""
from __future__ import annotations

import threading

from app.db import get_db, init_db
from app.seed import seed_database
from services import 仿真 as sim


def _prepare(tmp_path, monkeypatch) -> str:
    db = tmp_path / "edg_a.db"
    monkeypatch.setenv("DATABASE_PATH", str(db))
    init_db(str(db))
    seed_database(str(db))
    return str(db)


def _open(db: str) -> dict:
    with get_db(db) as conn:
        return sim.simulate_order(conn, 1, "多", "开", 1)


def test_concurrent_double_open_writes_two_edges(tmp_path, monkeypatch):
    db = _prepare(tmp_path, monkeypatch)
    barrier = threading.Barrier(2)
    results: list[dict] = []

    def worker():
        barrier.wait()
        results.append(_open(db))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    assert len(results) == 2
    assert all(r.get("ok") for r in results), results

    with get_db(db) as conn:
        fills = conn.execute("SELECT COUNT(*) c FROM 仿真成交").fetchone()["c"]
        edges = conn.execute("SELECT COUNT(*) c FROM 成交边").fetchone()["c"]
        positions = conn.execute(
            "SELECT COUNT(*) c FROM 仿真仓位 WHERE 状态='持仓'"
        ).fetchone()["c"]
        audit = sim.edge_audit(conn)
        occupancy = sim.occupancy_by_symbol(conn)

    # 并发双开：两条成交、两条边、两个仓位，缺一即丢边
    assert fills == 2, f"成交应两条，实际 {fills}"
    assert edges == 2, f"成交边应两条，实际 {edges}"
    assert positions == 2, f"占用应两仓，实际 {positions}"
    assert audit["丢边"] == 0, audit
    assert audit["齐套"] is True, audit
    # 占用改读含边集：占用手数 = 未平边手数
    assert occupancy.get(1, {}).get("占用手数") == 2, occupancy
