# -*- coding: utf-8 -*-
"""newtools 核心包。

分层（对齐 00_系统架构与数据流总览）：
    L1 捕获与驱动   config / window / capture / input_driver
    L2 视觉感知     mapdata / minimap / mainview / mobs / matcher / detectworker
    L3 状态与世界   platformgraph / topology / tracker / motionmodel / worldcoord
    L4 规划决策     combat（含战斗状态机 + 平台巡航状态机）
    L5 动作执行     motion（走位/跑跳/下跳/爬绳）
"""

__version__ = "0.1.0"
