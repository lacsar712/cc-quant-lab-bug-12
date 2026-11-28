"""入参校验与 API 守卫辅助。"""
from __future__ import annotations


def require_fields(body: dict, fields: list[str]) -> tuple[bool, str]:
    for f in fields:
        if f not in body or body[f] in (None, ""):
            return False, f"缺少字段 {f}"
    return True, ""


def positive_int(value, name: str = "值") -> tuple[bool, str, int]:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return False, f"{name}须为整数", 0
    if n <= 0:
        return False, f"{name}须大于零", 0
    return True, "", n


def finite_float(value, name: str = "值") -> tuple[bool, str, float]:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return False, f"{name}须为数字", 0.0
    if x != x:
        return False, f"{name}无效", 0.0
    return True, "", x


def sanitize_direction(raw: str) -> str:
    if raw in ("多", "买", "long", "BUY"):
        return "多"
    if raw in ("空", "卖", "short", "SELL"):
        return "空"
    return "多"


def sanitize_offset(raw: str) -> str:
    if raw in ("开", "open", "OPEN"):
        return "开"
    if raw in ("平", "close", "CLOSE"):
        return "平"
    return "开"


def _simedge_齐套() -> dict:
    """校验读真值边表；面板灯只作假值分列，禁止同册冒充齐套。"""
    from app.db import get_db
    from services import simedge as m
    from services import 仿真 as sim_svc

    with get_db() as conn:
        audit = sim_svc.edge_audit(conn)
    panel = m.dashboard()
    chip = panel.get("panel_chip")
    truth = audit["真值"]
    # 真值（边表实况）与假值（面板灯）分列：只有两者一致才算同册
    same_book = chip == truth
    # 齐套只认边表真值；面板灯假绿不得抬升齐套
    齐套 = bool(audit["齐套"])
    return {
        "chip": chip,
        "truth": truth,
        "齐套": 齐套,
        "真值": truth,
        "假值": chip,
        "同册": same_book,
        "假绿": (chip == "边表已亮") and not audit["齐套"],
        "成交总数": audit["成交总数"],
        "齐边数": audit["齐边数"],
        "丢边": audit["丢边"],
        "孤儿边": audit["孤儿边"],
        "影单分轨": audit["影单分轨"],
    }
