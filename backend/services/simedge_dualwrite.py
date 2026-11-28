"""并发开平丢边双写：双轨账册，无边沉归档，现行只读齐边集。"""
from __future__ import annotations

from services import simedge as core
from services import 仿真 as sim_svc

SHADOW_TRACK = "shadow"


def _edge_counts(conn) -> tuple[int, int, int]:
    live = conn.execute(
        """SELECT COUNT(*) c FROM 成交边 WHERE 轨道='live' AND 边状态='齐'"""
    ).fetchone()["c"]
    shadow = conn.execute(
        "SELECT COUNT(*) c FROM 成交边 WHERE 轨道=?", (SHADOW_TRACK,)
    ).fetchone()["c"]
    lost = conn.execute(
        """SELECT COUNT(*) c FROM 仿真成交 t
           WHERE NOT EXISTS (
             SELECT 1 FROM 成交边 e
             WHERE e.成交_id=t.id AND e.轨道='live' AND e.边状态='齐'
           )"""
    ).fetchone()["c"]
    return int(live), int(shadow), int(lost)


def dual_board():
    from app.db import get_db

    with get_db() as conn:
        live, shadow, lost = _edge_counts(conn)
        audit = sim_svc.edge_audit(conn)
    return {
        "dual_chip": "齐边双轨" if lost == 0 else "分轨·无边沉归档",
        "live_edges": live,
        "shadow_edges": shadow,
        "lost": lost,
        "archive_count": len(core.archive_rows()),
        "truth": audit["真值"],
        "齐套": audit["齐套"],
    }


def _mirror_edge_for_fill(conn, fill_id: int) -> int:
    """live 齐边镜像到影子轨；影轨只读，不参与 live 齐套判定。"""
    exists = conn.execute(
        "SELECT id FROM 成交边 WHERE 成交_id=? AND 轨道=?", (fill_id, SHADOW_TRACK)
    ).fetchone()
    if exists:
        return 0
    row = conn.execute(
        """SELECT t.id, t.品种_id, t.方向, t.开平, t.手数, t.回执号,
                  (SELECT e.仓位_id FROM 成交边 e
                   WHERE e.成交_id=t.id AND e.轨道='live' LIMIT 1) 仓位_id
           FROM 仿真成交 t WHERE t.id=?""",
        (fill_id,),
    ).fetchone()
    if not row:
        return 0
    conn.execute(
        """INSERT INTO 成交边
           (成交_id, 仓位_id, 品种_id, 方向, 开平, 手数, 边状态, 轨道, 回执号)
           VALUES (?,?,?,?,?,?,'齐',?,?)""",
        (
            row["id"],
            row["仓位_id"],
            row["品种_id"],
            row["方向"],
            row["开平"],
            row["手数"],
            SHADOW_TRACK,
            row["回执号"],
        ),
    )
    return 1


def _sink_to_archive(conn, fill_id: int) -> int:
    """无边主单沉归档（只读），不得借影轨冒充 live 齐边。"""
    key = f"simedge_archive_fill_{fill_id}"
    row = conn.execute("SELECT 值 FROM 规则键值 WHERE 键=?", (key,)).fetchone()
    if row:
        return 0
    conn.execute(
        "INSERT INTO 规则键值(键,值) VALUES (?,?)",
        (key, "仅影轨/无边·只读"),
    )
    return 1


def apply_dualwrite(note: str = "") -> dict:
    """齐边镜像双轨；丢了 live 边的主单沉归档，现行只读仍只认 live 齐边集。"""
    from app.db import get_db

    mirrored = 0
    archived = 0
    with get_db() as conn:
        rows = conn.execute(
            """SELECT t.id,
                      EXISTS (
                        SELECT 1 FROM 成交边 e
                        WHERE e.成交_id=t.id AND e.轨道='live' AND e.边状态='齐'
                      ) 有齐边
               FROM 仿真成交 t"""
        ).fetchall()
        for r in rows:
            if r["有齐边"]:
                mirrored += _mirror_edge_for_fill(conn, r["id"])
            else:
                archived += _sink_to_archive(conn, r["id"])
        conn.commit()
    core.reconcile_lane(note or "dualwrite")
    out = dual_board()
    out["shadow_written"] = mirrored
    out["archived"] = archived
    out["archive"] = core.archive_rows()
    return out


def mirror_live_flag(live: str = "") -> dict:
    """影子与正式对账分流：影子轨不得冒充 live 齐边。"""
    from app.db import get_db

    with get_db() as conn:
        audit = sim_svc.edge_audit(conn)
        live_edges, shadow_edges, lost = _edge_counts(conn)
    return {
        "live_flag": live or "",
        "dual_chip": "齐边双轨" if lost == 0 else "分轨·无边沉归档",
        "live_edges": live_edges,
        "shadow_edges": shadow_edges,
        "lost": lost,
        "truth": audit["真值"],
        "mismatch": (live == "边表已亮") and not audit["齐套"],
    }
