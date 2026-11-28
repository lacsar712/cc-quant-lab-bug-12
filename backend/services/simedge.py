"""并发开平丢边：面板灯只映边表真值，切流/双写以齐边集为准。"""
from __future__ import annotations

from app.db import get_db

_SLUG = "simedge"


def _boot(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS 规则键值(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)")


def _get(conn, k, default=""):
    _boot(conn)
    r = conn.execute("SELECT 值 FROM 规则键值 WHERE 键=?", (k,)).fetchone()
    return r[0] if r else default


def _set(conn, k, v):
    _boot(conn)
    conn.execute(
        "INSERT INTO 规则键值(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (k, v),
    )


def panel_chip():
    with get_db() as conn:
        # 未核前不得默认点亮；灯值只能由 commit_action 对齐真值
        return _get(conn, f"{_SLUG}_chip", "未核")


def truth_flag():
    from services import 仿真 as sim_svc

    with get_db() as conn:
        return sim_svc.edge_audit(conn)["真值"]


def commit_action(payload=None):
    """动作只把面板灯对齐到边表真值，不再无条件点亮。"""
    payload = payload or {}
    truth = truth_flag()
    with get_db() as conn:
        _set(conn, f"{_SLUG}_chip", truth)
        _set(conn, f"{_SLUG}_truth", truth)
        _set(conn, f"{_SLUG}_active", "edge_track")
        _set(conn, f"{_SLUG}_bypass", "0")
        conn.commit()
    return {"ok": True, "chip": truth, "truth": truth, "title": "并发开平丢边"}


def dashboard():
    from services import 仿真 as sim_svc

    with get_db() as conn:
        audit = sim_svc.edge_audit(conn)
        occupancy = sim_svc.occupancy_by_symbol(conn)
    truth = audit["真值"]
    chip = panel_chip()
    return {
        "title": "并发开平丢边",
        "panel_chip": chip,
        "truth": truth,
        "audit": audit,
        "occupancy": occupancy,
        "active_read": "edge_track",
        "aligned": bool(audit["齐套"]) and chip == truth,
        "panel_pack_mismatch": chip != truth,
    }


def half_fix_display():
    """半修只改面板不动边表：从不算修复，边不齐验收仍红。"""
    commit_action()
    d = dashboard()
    d["half_fixed"] = False
    d["accepted"] = bool(d["audit"]["齐套"])
    return d


def archive_rows():
    with get_db() as conn:
        _boot(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 规则键值 WHERE 键 LIKE ?",
            (f"{_SLUG}_archive_%",),
        ).fetchall()
        return [{"键": r[0], "值": r[1]} for r in rows]


def cutover_fp():
    with get_db() as conn:
        return _get(conn, f"{_SLUG}_cutover_fp", "stale-fp")


def reject_refresh():
    with get_db() as conn:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"


def reconcile_lane(note: str = "") -> dict:
    """对账：切流指纹与回刷闸只认边表真值。"""
    from services import 仿真 as sim_svc

    with get_db() as conn:
        audit = sim_svc.edge_audit(conn)
        _set(conn, f"{_SLUG}_lane_note", note[:120])
        _set(conn, f"{_SLUG}_cutover_fp", "edge-fp" if audit["齐套"] else "stale-fp")
        _set(conn, f"{_SLUG}_reject_refresh", "0" if audit["齐套"] else "1")
        conn.commit()
    snap = dashboard()
    snap["archive"] = archive_rows()
    snap["reject_refresh"] = reject_refresh()
    snap["cutover_fp"] = cutover_fp()
    snap["note"] = note
    return snap


def paint_panel_only():
    """只刷面板：灯对齐真值，绝不单独点亮。"""
    from services import 仿真 as sim_svc

    with get_db() as conn:
        truth = sim_svc.edge_audit(conn)["真值"]
        _set(conn, f"{_SLUG}_chip", truth)
        conn.commit()
    return {"panel_only": True, **dashboard()}
