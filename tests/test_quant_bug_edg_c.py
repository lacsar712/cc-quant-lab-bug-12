# -*- coding: utf-8 -*-
"""争用失败测：并发开平互盖边。

两路「开→平」同时顶边锁，任一成交边不得被另一路覆盖；
平仓只能有一路成功，失败一路不得留下无边的成交主单。
"""
from __future__ import annotations

import threading

from app.db import get_db, init_db
from app.seed import seed_database
from services import 仿真 as sim


def _prepare(tmp_path, monkeypatch) -> str:
    db = tmp_path / "edg_c.db"
    monkeypatch.setenv("DATABASE_PATH", str(db))
    init_db(str(db))
    seed_database(str(db))
    return str(db)


def test_concurrent_open_close_pairs_do_not_overwrite_edges(tmp_path, monkeypatch):
    db = _prepare(tmp_path, monkeypatch)
    barrier = threading.Barrier(2)
    results: list[dict] = []

    def worker():
        barrier.wait()
        with get_db(db) as conn:
            opened = sim.simulate_order(conn, 1, "多", "开", 1)
            closed = sim.simulate_order(conn, 1, "多", "平", 1)
        results.append({"open": opened, "close": closed})

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    assert len(results) == 2
    assert all(r["open"].get("ok") for r in results), results

    with get_db(db) as conn:
        fills = conn.execute("SELECT COUNT(*) c FROM 仿真成交").fetchone()["c"]
        edges = conn.execute("SELECT COUNT(*) c FROM 成交边").fetchone()["c"]
        open_edges = conn.execute(
            "SELECT COUNT(*) c FROM 成交边 WHERE 开平='开'"
        ).fetchone()["c"]
        close_edges = conn.execute(
            "SELECT COUNT(*) c FROM 成交边 WHERE 开平='平'"
        ).fetchone()["c"]
        distinct_pos = conn.execute(
            "SELECT COUNT(DISTINCT 仓位_id) c FROM 成交边 WHERE 开平='开'"
        ).fetchone()["c"]
        audit = sim.edge_audit(conn)
        occupancy = sim.occupancy_by_symbol(conn)

    # 两路开仓各自落边，互不覆盖
    assert open_edges == 2, f"开边应两条，实际 {open_edges}"
    assert distinct_pos == 2, f"开边应挂在两个不同仓位上，实际 {distinct_pos}"
    # 胜负各一路：成交边与成交主单数目严格对齐，总边数 == 总成交数
    assert edges == fills, f"成交边 {edges} 与成交 {fills} 不齐"
    assert close_edges == sum(1 for r in results if r["close"].get("ok")), results
    assert 0 <= close_edges <= 2
    assert audit["丢边"] == 0, audit
    assert audit["齐套"] is True, audit
    # 两笔开、平掉其中一笔后，占用手数 = 未平开边
    assert occupancy.get(1, {}).get("占用手数") == open_edges - close_edges, occupancy
