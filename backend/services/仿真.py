"""仿真开平仓与成交簿。"""
from __future__ import annotations

import random
from datetime import datetime

from app.config import Config
from app.db import rows_to_list

from services import 品种 as sym_svc
from services import 规则 as rule_svc
from services import 风控 as risk_svc


def _ticket() -> str:
    return "SIM" + datetime.now().strftime("%H%M%S") + str(random.randint(10000, 99999))


def list_positions(conn) -> list[dict]:
    cur = conn.execute(
        """SELECT p.id, p.品种_id, p.方向, p.手数, p.开仓价, p.浮盈, p.状态, p.开仓时间,
                  s.代码, s.名称
           FROM 仿真仓位 p
           JOIN 品种 s ON s.id = p.品种_id
           WHERE p.状态='持仓' ORDER BY p.id DESC"""
    )
    return rows_to_list(cur)


def list_trades(conn, limit: int = 80) -> list[dict]:
    cur = conn.execute(
        """SELECT t.id, t.品种_id, t.方向, t.开平, t.手数, t.成交价, t.手续费, t.成交时间, t.回执号,
                  s.代码,
                  (SELECT e.边状态 FROM 成交边 e
                   WHERE e.成交_id=t.id AND e.轨道='live' LIMIT 1) 边状态,
                  (SELECT e.id FROM 成交边 e
                   WHERE e.成交_id=t.id AND e.轨道='live' LIMIT 1) 边_id
           FROM 仿真成交 t
           JOIN 品种 s ON s.id = t.品种_id
           ORDER BY t.id DESC LIMIT ?""",
        (limit,),
    )
    return rows_to_list(cur)


def _last_price(conn, symbol_id: int) -> float:
    row = conn.execute(
        "SELECT 收 FROM K线 WHERE 品种_id=? ORDER BY 时间 DESC LIMIT 1",
        (symbol_id,),
    ).fetchone()
    if row:
        return float(row["收"])
    sym = sym_svc.get_symbol(conn, symbol_id)
    return 100.0 if not sym else sym.get("最小跳动", 1) * 1000


def simulate_order(
    conn,
    symbol_id: int,
    direction: str,
    offset: str,
    lots: int,
    price: float | None = None,
) -> dict:
    sym = sym_svc.get_symbol(conn, symbol_id)
    if not sym:
        return {"ok": False, "error": "品种不存在"}
    lots = int(lots)
    if lots <= 0:
        return {"ok": False, "error": "手数须为正整数"}
    direction = direction if direction in ("多", "空") else "多"
    offset = offset if offset in ("开", "平") else "开"
    px = float(price) if price else _last_price(conn, symbol_id)
    slip = int(rule_svc.get_rule(conn, "slippage_ticks", "2"))
    px += sym["最小跳动"] * slip * (1 if direction == "多" else -1)
    # 占用改读含边集：开边未平的手数计入占用，平边不占
    open_lots = _occupied_lots(conn, symbol_id)
    comm_rate = float(rule_svc.get_rule(conn, "commission_rate", "0.00015"))
    fee = round(px * lots * sym["合约乘数"] * comm_rate, 2)
    ticket = _ticket()

    # 顶部事务：锁内重读占用、写成交/仓位/边，一起提交
    own_txn = not conn.in_transaction

    def _fail():
        if own_txn and conn.in_transaction:
            conn.execute("ROLLBACK")

    # 顶边锁：同一品种并发开平在写边前串行，避免边被互盖
    if own_txn:
        conn.execute("BEGIN IMMEDIATE")
    try:
        # 锁内重读占用，防事务外快照被并发绕过
        locked_lots = _occupied_lots(conn, symbol_id)
        guard = risk_svc.check_order_guard(
            conn, symbol_id, offset, lots, max(open_lots, locked_lots)
        )
        if not guard.get("ok"):
            _fail()
            risk_svc.raise_alert(
                conn,
                "拦截",
                "下单超额",
                guard.get("message", "风控拒绝"),
                f"品种 {sym['代码']} 请求 {offset}{lots}手",
            )
            return {"ok": False, "error": guard.get("message"), "risk": True}

        pos_id = None
        if offset == "平":
            pos = conn.execute(
                """SELECT id, 手数, 开仓价 FROM 仿真仓位
                   WHERE 品种_id=? AND 方向=? AND 状态='持仓' ORDER BY id LIMIT 1""",
                (symbol_id, direction),
            ).fetchone()
            if not pos:
                _fail()
                return {"ok": False, "error": "无可平仓位"}
            pos_id = pos["id"]

        conn.execute(
            """INSERT INTO 仿真成交 (品种_id, 方向, 开平, 手数, 成交价, 手续费, 回执号)
               VALUES (?,?,?,?,?,?,?)""",
            (symbol_id, direction, offset, lots, round(px, 4), fee, ticket),
        )
        fill_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        if offset == "开":
            conn.execute(
                """INSERT INTO 仿真仓位 (品种_id, 方向, 手数, 开仓价, 浮盈, 状态)
                   VALUES (?,?,?,?,0,'持仓')""",
                (symbol_id, direction, lots, round(px, 4)),
            )
            pos_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        else:
            pl = (px - pos["开仓价"]) * lots * sym["合约乘数"]
            if direction == "空":
                pl = -pl
            conn.execute(
                "UPDATE 仿真仓位 SET 状态='已平', 浮盈=? WHERE id=?",
                (round(pl, 2), pos_id),
            )

        # 成交边与主单同生：一笔成交一条边，事务内一起提交
        _write_edge(conn, fill_id, pos_id, symbol_id, direction, offset, lots, ticket)
        if own_txn:
            conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "ok": True,
        "ticket": ticket,
        "price": round(px, 4),
        "fee": fee,
        "symbol": sym["代码"],
        "direction": direction,
        "offset": offset,
        "lots": lots,
        "edge": True,
    }


def _write_edge(
    conn,
    fill_id: int,
    pos_id: int | None,
    symbol_id: int,
    direction: str,
    offset: str,
    lots: int,
    ticket: str,
) -> None:
    conn.execute(
        """INSERT INTO 成交边
           (成交_id, 仓位_id, 品种_id, 方向, 开平, 手数, 边状态, 轨道, 回执号)
           VALUES (?,?,?,?,?,?,'齐','live',?)""",
        (fill_id, pos_id, symbol_id, direction, offset, lots, ticket),
    )


def _occupied_lots(conn, symbol_id: int) -> int:
    """占用 = 未平开边手数之和（含边集），非只看仓位表。"""
    row = conn.execute(
        """SELECT COALESCE(SUM(e.手数),0) c
           FROM 成交边 e
           WHERE e.品种_id=? AND e.开平='开' AND e.轨道='live' AND e.边状态='齐'
             AND NOT EXISTS (
               SELECT 1 FROM 成交边 c
               WHERE c.仓位_id=e.仓位_id AND c.开平='平' AND c.轨道='live'
             )""",
        (symbol_id,),
    ).fetchone()
    return int(row["c"])


def occupancy_by_symbol(conn) -> dict[int, dict]:
    """按品种汇总占用与齐边，页面/校验共读同一集合。"""
    rows = conn.execute(
        """SELECT 品种_id, 开平, SUM(手数) 手数, COUNT(*) 边数
           FROM 成交边 WHERE 轨道='live' AND 边状态='齐'
           GROUP BY 品种_id, 开平"""
    ).fetchall()
    out: dict[int, dict] = {}
    for r in rows:
        item = out.setdefault(
            r["品种_id"], {"开边手数": 0, "平边手数": 0, "开边数": 0, "平边数": 0}
        )
        if r["开平"] == "开":
            item["开边手数"] += int(r["手数"])
            item["开边数"] += int(r["边数"])
        else:
            item["平边手数"] += int(r["手数"])
            item["平边数"] += int(r["边数"])
    for sid, item in out.items():
        item["占用手数"] = _occupied_lots(conn, sid)
        item["齐边"] = item["开边数"] + item["平边数"]
    return out


def edge_audit(conn) -> dict:
    """真值：逐笔成交核 live 齐边，丢边即不齐；影轨单列不并入。"""
    total = conn.execute("SELECT COUNT(*) c FROM 仿真成交").fetchone()["c"]
    edged = conn.execute(
        """SELECT COUNT(*) c FROM 仿真成交 t
           WHERE EXISTS (
             SELECT 1 FROM 成交边 e
             WHERE e.成交_id=t.id AND e.轨道='live' AND e.边状态='齐'
           )"""
    ).fetchone()["c"]
    orphan = conn.execute(
        """SELECT COUNT(*) c FROM 成交边 e
           WHERE NOT EXISTS (SELECT 1 FROM 仿真成交 t WHERE t.id=e.成交_id)"""
    ).fetchone()["c"]
    shadow_edges = conn.execute(
        "SELECT COUNT(*) c FROM 成交边 WHERE 轨道='shadow'"
    ).fetchone()["c"]
    # 只有影边、没有 live 边的主单：分轨，不得冒充齐套
    shadow_only = conn.execute(
        """SELECT COUNT(*) c FROM 仿真成交 t
           WHERE EXISTS (SELECT 1 FROM 成交边 e WHERE e.成交_id=t.id AND e.轨道='shadow')
             AND NOT EXISTS (
               SELECT 1 FROM 成交边 e
               WHERE e.成交_id=t.id AND e.轨道='live' AND e.边状态='齐'
             )"""
    ).fetchone()["c"]
    lost = total - edged
    return {
        "成交总数": total,
        "齐边数": edged,
        "丢边": lost,
        "孤儿边": orphan,
        "影边数": shadow_edges,
        "影单分轨": shadow_only,
        "齐套": lost == 0 and orphan == 0,
        "真值": "齐边" if lost == 0 and orphan == 0 else "边行丢失",
    }


def refresh_floating_pnl(conn) -> int:
    updated = 0
    rows = conn.execute(
        """SELECT p.id, p.品种_id, p.方向, p.手数, p.开仓价, s.合约乘数
           FROM 仿真仓位 p JOIN 品种 s ON s.id=p.品种_id WHERE p.状态='持仓'"""
    ).fetchall()
    for r in rows:
        px = _last_price(conn, r["品种_id"])
        pl = (px - r["开仓价"]) * r["手数"] * r["合约乘数"]
        if r["方向"] == "空":
            pl = -pl
        conn.execute("UPDATE 仿真仓位 SET 浮盈=? WHERE id=?", (round(pl, 2), r["id"]))
        updated += 1
    return updated