"""并发开平丢边切流：无边拒回刷，现行只读齐边集。"""
from __future__ import annotations

from services import simedge as core
from services import 仿真 as sim_svc


def board():
    """切流看板直接读边表真值，不再伪造 stale 指纹。"""
    d = core.dashboard()
    d["cutover_fp"] = core.cutover_fp()
    d["reject_refresh"] = core.reject_refresh()
    return d


def append_cutover(ref_id: int, note: str = "") -> dict:
    """切流前先核边：有丢边则拒回刷（reject_refresh=1），齐边才切。"""
    from app.db import get_db

    with get_db() as conn:
        audit = sim_svc.edge_audit(conn)
    if not audit["齐套"]:
        with get_db() as conn:
            conn.execute(
                """INSERT INTO 规则键值(键,值) VALUES ('simedge_reject_refresh','1')
                   ON CONFLICT(键) DO UPDATE SET 值='1'"""
            )
            conn.commit()
        d = board()
        d["ref_id"] = ref_id
        d["reject_refresh"] = True
        d["reject_reason"] = f"丢边 {audit['丢边']} 条，拒回刷"
        return d
    core.reconcile_lane(note or f"cutover-{ref_id}")
    with get_db() as conn:
        conn.execute(
            """INSERT INTO 规则键值(键,值) VALUES ('simedge_cutover_fp','edge-fp')
               ON CONFLICT(键) DO UPDATE SET 值='edge-fp'"""
        )
        conn.commit()
    d = board()
    d["ref_id"] = ref_id
    d["cutover_fp"] = "edge-fp"
    return d


def stale_refresh_guard() -> dict:
    from app.db import get_db

    with get_db() as conn:
        audit = sim_svc.edge_audit(conn)
    return {
        "reject_refresh": not audit["齐套"],
        "stale": not audit["齐套"],
        "chip": core.panel_chip(),
        "truth": audit["真值"],
    }
