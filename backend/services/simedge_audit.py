"""并发开平丢边审计汇总。"""
from __future__ import annotations

from services import simedge as core
from services import simedge_cutover as cut
from services import simedge_dualwrite as dual
from services import 仿真 as sim_svc


def audit_summary():
    from app.db import get_db

    with get_db() as conn:
        audit = sim_svc.edge_audit(conn)
        occupancy = sim_svc.occupancy_by_symbol(conn)
        edges = conn.execute(
            """SELECT id, 成交_id, 仓位_id, 品种_id, 方向, 开平, 手数, 边状态, 轨道, 回执号, 生成时间
               FROM 成交边 ORDER BY id DESC LIMIT 200"""
        ).fetchall()
    return {
        "core": core.dashboard(),
        "cutover": cut.board(),
        "dual": dual.dual_board(),
        "audit": audit,
        "occupancy": occupancy,
        "edges": [{k: r[k] for k in r.keys()} for r in edges],
    }
