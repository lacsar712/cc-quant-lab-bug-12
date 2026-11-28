# -*- coding: utf-8 -*-
"""骨签 quant-bug-12-并发丢边：验收口径与回滚说明。

缺陷：并发开平两笔请求丢其中一条成交边，占用与成交不齐；跨仿真与校验两层。
修复：成交边与主单同生；无边拒回刷；占用改读含边集；齐边双轨，无边沉归档只读；
     校验读真值边表，真假值分列，半修（只改提示/面板）不算修复。
"""
from __future__ import annotations

CONTRACT = {
    "slug": "quant-bug-12-并发丢边",
    "tests": [
        "tests/test_quant_bug_edg_a.py",  # 失败测甲：并发双开两条边
        "tests/test_quant_bug_edg_b.py",  # 失败测乙：校验不得把无边影标齐套绿
        "tests/test_quant_bug_edg_c.py",  # 争用失败测：并发开平互盖边
        "tests/test_quant_bug_edg_d.py",  # 联调：双写/切流/影子对账分流
    ],
    "must_hold": [
        "并发开平两条成交边，缺一即不齐",
        "校验齐套只认 live 齐边集，影边单列不冒充",
        "面板灯不得默认点亮；半修不算修复",
        "切流有丢边则拒回刷",
        "占用 = 未平 live 开边手数",
    ],
    "do_not_touch": ["撮合算法", "滑点/手续费口径"],
}


def contract() -> dict:
    return dict(CONTRACT)
