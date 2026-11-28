# -*- coding: utf-8 -*-
"""失败测乙：校验层不得把无边影标成齐套绿。

影子轨（shadow）丢边时，现行只读轨必须报不齐；
真值与假值分列，禁止同册冒充齐套。
"""
from __future__ import annotations

from app.db import get_db, init_db
from app.seed import seed_database
from services import 仿真 as sim
from services import 校验 as val
from services import simedge as core


def _prepare(tmp_path, monkeypatch) -> str:
    db = tmp_path / "edg_b.db"
    monkeypatch.setenv("DATABASE_PATH", str(db))
    init_db(str(db))
    seed_database(str(db))
    return str(db)


def test_validation_not_green_when_fill_has_no_edge(tmp_path, monkeypatch):
    db = _prepare(tmp_path, monkeypatch)

    # 影子轨丢边：只有成交主单，落不到边（旧轨残影）
    with get_db(db) as conn:
        conn.execute(
            """INSERT INTO 仿真成交 (品种_id, 方向, 开平, 手数, 成交价, 手续费, 回执号)
               VALUES (?,?,?,?,?,?,?)""",
            (1, "多", "开", 1, 3450.0, 1.0, "SHADOW-NO-EDGE"),
        )
        # 假绿面板：灯被写死点亮，但边表缺边
        conn.execute(
            "INSERT INTO 规则键值(键,值) VALUES ('simedge_chip','边表已亮') "
            "ON CONFLICT(键) DO UPDATE SET 值='边表已亮'"
        )

    report = val._simedge_齐套()
    assert report["齐套"] is False, report
    # 校验必须识别出这是假绿，且真假值分列不同册
    assert report.get("假绿") is True, report
    assert report.get("同册") is False, report
    assert report.get("真值") != "边表已亮", report
    assert report.get("假值") == "边表已亮", report

    # 仿真层审计也必须识别出这一条丢边
    with get_db(db) as conn:
        audit = sim.edge_audit(conn)
    assert audit["丢边"] >= 1, audit
    assert audit["齐套"] is False, audit


def test_shadow_edge_alone_cannot_turn_validation_green(tmp_path, monkeypatch):
    """影轨有边、live 无边：必须分轨且不齐，影子不得冒充正式。"""
    db = _prepare(tmp_path, monkeypatch)
    with get_db(db) as conn:
        conn.execute(
            """INSERT INTO 仿真成交 (品种_id, 方向, 开平, 手数, 成交价, 手续费, 回执号)
               VALUES (?,?,?,?,?,?,?)""",
            (1, "多", "开", 1, 3450.0, 1.0, "SHADOW-ONLY"),
        )
        fill_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            """INSERT INTO 成交边
               (成交_id, 仓位_id, 品种_id, 方向, 开平, 手数, 边状态, 轨道, 回执号)
               VALUES (?,?,?,?,?,?,'齐','shadow',?)""",
            (fill_id, None, 1, "多", "开", 1, "SHADOW-ONLY"),
        )

    with get_db(db) as conn:
        audit = sim.edge_audit(conn)
    assert audit["影边数"] == 1, audit
    assert audit["影单分轨"] == 1, audit
    assert audit["丢边"] == 1, audit
    assert audit["齐套"] is False, audit

    report = val._simedge_齐套()
    assert report["齐套"] is False, report
    assert report["真值"] == "边行丢失", report


def test_validation_green_only_when_edges_complete(tmp_path, monkeypatch):
    db = _prepare(tmp_path, monkeypatch)
    with get_db(db) as conn:
        assert sim.simulate_order(conn, 1, "多", "开", 1).get("ok")

    report = val._simedge_齐套()
    assert report["齐套"] is True, report
    assert report["真值"] == "齐边", report


def test_half_fix_display_and_panel_only_do_not_pass_acceptance(tmp_path, monkeypatch):
    """半修只改成交提示/面板，不改边表：占用对不上，验收仍红。"""
    db = _prepare(tmp_path, monkeypatch)
    with get_db(db) as conn:
        conn.execute(
            """INSERT INTO 仿真成交 (品种_id, 方向, 开平, 手数, 成交价, 手续费, 回执号)
               VALUES (?,?,?,?,?,?,?)""",
            (1, "多", "开", 1, 3450.0, 1.0, "HALF-NO-EDGE"),
        )

    half = core.half_fix_display()
    assert half["half_fixed"] is False, half
    assert half["accepted"] is False, half
    assert half["audit"]["齐套"] is False, half["audit"]

    painted = core.paint_panel_only()
    assert painted["panel_chip"] == "边行丢失", painted
    assert painted["audit"]["齐套"] is False, painted

    report = val._simedge_齐套()
    assert report["齐套"] is False, report
