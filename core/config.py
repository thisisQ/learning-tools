# -*- coding: utf-8 -*-
"""全局配置：路径 + 全部可调参数。

分组严格对齐架构文档：
    window / capture          -> 00 §1 Layer1
    minimap / motion_model    -> 01
    mainview                  -> 02
    mobdetect / mot           -> 03
    platform / action_edges   -> 04
    patrol / combat / input   -> 05

约定：这里只放「谁都要读」的数值，业务状态一律不进配置文件。
"""

from __future__ import annotations

import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, "logs")
CONF_FILE = os.path.join(ROOT, "config.json")

# 资源根（2026-12-11 清理后改成项目自己的 assets）。
# 原来是 `../StudyTools/assets`（旧项目那份），但实测没有任何代码真的读它：
# `monsters.tpl` 直接指 `ROOT/assets/mobs`，`lie_ui`/`templates`/`maps`/`skills.json`
# 都在自己的 assets 里，`mainview._resolve()` 又先试项目根。旧项目的 assets
# 从来没有命中过任何一条相对路径（它的 templates/ 根本不存在）。
# 所以改成项目内，旧目录整个删掉也不会有悬空路径。
DEFAULT_ASSETS = os.path.abspath(os.path.join(ROOT, "assets"))

# 地图库（唯一来源，旧 io_json 已废弃）：原始解包数据。
# 狩猎地图/<中文名>_<9位ID>_json.json + 同名 _小地图.png，共 332 张。
# 怪种来自地图 json 的 life（type=="m"），坐标不读。
DEFAULT_MAPLIB = r"C:/Users/43432/Desktop/冒险岛资源/解包数据"

# 怪物模板源：解包数据的「怪物」目录（163 种，每只 _怪物贴图.png 图集 + _json.json）。
# 模板已切好放在 config.monsters.tpl（assets/mobs），日常不扫源目录。
DEFAULT_MONSTER_SRC = os.path.join(DEFAULT_MAPLIB, "怪物")

# 逐帧素材：io下载/GMS83帧/<ID>_<名字>/<ID>_<名字>_<动作>_<帧号>.png
# 每帧一个独立 PNG（4 通道），动作名与帧号写在文件名里 —— 建库不再需要
# 从紧凑图集猜帧集合，也不需要锚点图反查块归属。
DEFAULT_MONSTER_FRAMES = os.path.join(DEFAULT_MAPLIB, "io下载", "GMS83帧")

DEFAULTS: dict = {
    "assets": DEFAULT_ASSETS,
    "maplib": {
        "root": DEFAULT_MAPLIB,      # 解包数据根目录，空串 = 地图全不可用
    },

    # ---------------- 地图识别（00 §1 B4 MapResolver） ----------------
    # 只做「读小地图标题 → map_id」。怪物种类映射走 mapdata 的 life，不在这里。
    "ocr": {
        "enabled": True,
        # 标题带：内框往上取多少像素（01 §1 只说 1~3 行，没给高度，实测再调）
        "band_h": 64,
        "band_pad": 4,               # 横向外扩，防止首字贴边被切掉
        "score_min": 0.50,           # OCR 自带置信度下限
        "scale": 1.0,                # 实测 11px 中文 1x 就够，放大无收益
        # 模糊匹配：形近字（三叉路→三又路）靠它兜。0.60 以下宁可判不认识。
        "fuzzy_cutoff": 0.60,
        "gap_min": 0.05,             # 前两名咬太近算歧义，不给答案
        "vote_first": 2,             # 首次认定要连续几次一致（无图时赶紧定下来）
        "vote_need": 3,              # 已认定后换图要连续几次一致（宁可不换）
        # 单次 OCR 实测 200~240ms，已认定后多久复查一次
        "interval_sec": 4.0,
        # 还没认出地图时的重试间隔（视觉 30fps 每帧都塞只会全是丢帧）
        "interval_cold": 0.5,
        # 小地图指纹（core/mapfinger.py）：OCR 只缩到一族、或干脆认不出时的第二证据。
        # 起因：OCR 把「射手训练场Ⅰ」的 Ⅰ 稳定读成「！」（1x~6x 全错，置信度 0.83），
        # 而库里 Ⅰ/Ⅱ/Ⅲ 是三张不同的图（104040000/001/002），文字层面分不开。
        # 实测：正确图 0.70，第二名 0.40；建库 296 张 252ms，单帧比对 0.21ms。
        "fp_enabled": True,
        "fp_min": 0.55,              # 指纹相关下限，低于它宁可继续"未识别"
        "fp_gap": 0.12,              # 第一必须领先第二这么多，否则算分不开
        "fp_occl": 0.35,             # 已认定地图掉到这以下 = 小地图被压住，只提示不换图
        "fp_warn_sec": 10.0,         # 遮挡提示限流（同一状态 10s 内只记一次）
    },
    "monsters": {
        "src": DEFAULT_MONSTER_SRC,  # 解包数据/怪物（<名>_<ID>_json.json + 同名图集）
        # 逐帧素材库：<ID>_<名字>/<ID>_<名字>_<动作>_<帧号>.png
        # 用户 2026-12-01 拍板：建库只用这一套，动作名和帧号直接来自文件名，
        # 不再从紧凑图集猜帧集合，也不再依赖锚点图反查块。
        "frames": DEFAULT_MONSTER_FRAMES,
        # 建库只保留这些动作（其余 die1/attack/skill/regen 一律不进模板库）
        # hit1 = 受击僵直，怪挨打时会切过去，旧库没有它，站桩输出时那批怪全漏。
        "keep_acts": ["stand", "move", "fly", "jump", "hit1"],
        # 模板库输出目录（03 §3.1 的 templates/<MobID>/），必须放本项目内
        "tpl": os.path.join(ROOT, "assets", "mobs"),
        # 锚点素材库：<名>_<ID>/<名>_<ID>_<动作>_<帧号>_锚点.png
        # 建库时拿它做两件事：①反查哪几个切块才是真帧 ②锚点直接用它的位置。
        # 不再跑 03 §3.2 的 Sobel 自动提取（见 mobs.py 顶部说明）。
        "anchors": os.path.join(os.path.dirname(DEFAULT_MAPLIB), "怪物锚点"),
        # 图集切帧：alpha 连通域当模板，碎块过滤门槛（相对最大块面积 / 绝对像素）
        # keep_ratio 0.12 而不是 0.25：绿水灵有个 31x40 的窄姿态块只有最大块的
        # 23%，按 0.25 会被当成碎块丢掉，直接少一个姿态覆盖（实测漏检就出在这）。
        "keep_ratio": 0.12,
        "min_area": 120,
        "min_side": 10,
    },

    # ---------------- L1 窗口与捕获 ----------------
    "window": {
        "title_keyword": "冒险岛",   # 空串 = 按 pick 时记录的 hwnd
        "hwnd": 0,                   # 上次绑定的窗口，0 = 重新找
        "client_only": True,         # 只抓客户区，混进标题栏会让坐标全错
    },
    "capture": {
        "fps": 60,
        "fast_path": True,           # BitBlt + DIBSection 复用，比 ImageGrab 快一倍
        # 相对客户区的裁剪 [x, y, w, h]。窗口被拉大时游戏本体仍是 1:1 渲染，
        # 右下会留大片黑边，不裁掉会让画面中心、宽高比、模板尺度全部失真。
        # null = 不裁（selfcheck 会自动量出建议值）。
        "crop": None,
    },

    # ---------------- L1 输入（只用 Pico 开发板） ----------------
    "input": {
        "port": "",                  # 空 = 自动探测 CDC/COM
        "baudrate": 115200,
        "timeout": 0.5,
        "random_delay_ms": 8,        # 拟人化扰动 ±ms
        "release_all_on_exit": True,
    },

    # ---------------- L2 小地图（01） ----------------
    "minimap": {
        "roi": [0.40, 0.35],         # 只在左上 40% x 35% 找内框
        "canny": [30, 100],
        # 位置只排除「贴到画面外」和「掉到画面中部」的离谱候选。实测 4 张不同地图的
        # 画布原点恒为 (6, 72)，所以 y 下限给到 40 足够，不必收到文档的 60。
        # 尺寸门槛按「画布」定：视口实测 144x118 / 210x90 / 210x70 / 269x124，
        # 新库 296 张 canvas 宽 48~326、高 50~420；min 100/80 会漏掉一半以上的图。
        "geom": {"x": [0, 30], "y": [40, 130], "min_w": 36, "min_h": 36, "aspect": [0.12, 6.0]},
        # ratio_gt 0.55：实测画布原始暗度 0.60/0.67/0.79/0.81，干扰项全部 <= 0.45，
        # fill_gt 0.60 是「矩形度」主判据（画布 0.66~0.97，干扰项 <= 0.45）。
        "dark": {"bgr_lt": 85, "ratio_gt": 0.55, "fill_gt": 0.60, "mean_lt": 140},
        "yellow_hsv": [[22, 80, 185], [32, 255, 255]],
        "dot_sizes": [[4, 4], [4, 5], [5, 4], [5, 5], [6, 5], [5, 6], [6, 6], [6, 7], [7, 6], [7, 7]],
        "dot_area": [5, 60],
        "dot_density": 0.28,
        "dot_score_w": {"core": 1.35, "std": 1.00, "area": 0.55, "square": 0.35, "density": 0.45, "sym": 0.55},
        # 质心细化：黄点是硬边 sprite（实测 6x6、质心恒 x.5），拿不到真亚像素，
        # 只能把抗锯齿的亮度差用上，并且限幅 —— 粘到黄色平台线时质心会被拖走。
        "dot_refine": True,
        "dot_refine_limit": 0.5,
        "template_lock_score": 0.92, # 掩膜模板续跟踪门槛
        "template_search_radius": 20,
        "red_bgr": [180, 75, 75],    # R>180 G<75 B<75
        "portal_bgr": [180, 130, 100],  # B>180 G>130 R<100
    },

    # ---------------- L3 小地图 → 世界坐标（01 §5） ----------------
    "worldcoord": {
        # canvas 可信度门槛（边缘结构相关）。新库实测：西部树林 104020000 视口
        # 269x124 对 canvas 270x124 得 0.64、第二名只有 0.28，配得很干净。
        # 旧库同图是 0.21（旧库这张 canvas 159x168 根本是别的形状）。
        # 低于它就 confident=False，上层必须降级成画面内坐标，不能拿错的去导航。
        "verify_min": 0.45,
    },

    # ---------------- L3 运动学（01 §7） ----------------
    "motion_model": {
        # 全速 125px/s @100%（01 §7.1）。2026-12-02 用内存真值重标定：
        # 15 个单调行走段实测 118~128、中位 122.9，与文档 125 吻合。
        # 早先标出 68 是测量方法的产物——当时把「走走停停」的整段摊进平均速度，
        # 停顿被算成了低速。连续行走段证明真实全速就是 123，不要再用 70。
        "v_max": 125.0,
        "speed_percent": 100.0,
        "push_accel": 1500.0,
        "drag_accel": 900.0,
        # quantum 不在这里写死：运行时按**视口宽**覆盖（world_w / 视口像素），
        # 这张图 16.1、三叉路 9~11。见 worldcoord.solve()。
        # 2026-12-02 起 quantum 只剩「量化步长」这一个含义：它不再当 correct() 的
        # 软拉齐门限（那个 EMA 已删，实测 60s 里 0 次走进重置分支，只制造滞后）。
        # 跳变清速度改用 motionmodel.JUMP_RESET_PX=48 的绝对门限。
        "quantum": 40.0,
        # 开：模型的价值在于「按键推力积分」填补两次观测之间的空档（01 §7.1）。
        # 推力由 MotionController.dir_hook 每帧喂 set_direction()，probe_combat 里
        # 已接到 wc.motion。关掉的话 solve 里只剩 raw 量化台阶（1 格 16px），
        # 走位容差比台阶还小时必然反复超时 —— 这是实机三轮"差±8"的真因。
        "enabled": True,
    },

    # ---------------- L3 拓扑吸附（01 §6） ----------------
    "snap": {
        # 黄点高出脚底平台面的距离，**世界像素**。它不是世界常量：
        # 射手训练场Ⅰ(104040000) 实测 8（内存真值 (398,215) vs 黄点 (396,207)）、
        # 遗迹之墓4(101030108) **38.3**、三叉路(104010000) 109；旧值 56 还是
        # 125% 缩放下标的。写死任何一个值，换图后都会偏出 stand_tol(40) →
        # 吸附全灭 → 标定收不到样本 → 死锁。
        # 所以给 0.0 表示「未知」，由 solve() 的候选兜底按当前平台反推。
        # 2026-12-10 从 8.0 改成 0.0：8.0 是射手训练场那张图的值，在别的图上
        # 每次启动都要先白失败一轮才校正回来。
        "dot_offset_world": 0.0,
        # 偏移的物理下限（世界 px）。黄点画在角色身上，offset = 黄点高出脚底的距离，
        # 角色身高 55 起，物理上不可能小于 30 —— 小于它的候选只可能是「读数错了」。
        # 2026-12-10 14:42 那轮：起手 bias=0，snap 把 P4(raw_y=15) 吸到 P2(面 25.6)，
        # 反推 cand=10.6，calibrator 攒 24 帧后采纳成 9 并锁死 _bias_ok，
        # 之后兜底永久关闭、人掉到 P1（差 42）再也回不来，20 次「解不出当前平台」。
        # 射手训练场Ⅰ(104040000) 实测 offset 只有 8 —— 那张图必须在 config.json 的
        # snap 段里把这一项配 0（同时 dot_offset_world 配 8），否则该图所有候选
        # 都被下限拒掉、永远吸附不上。
        "dot_offset_min_world": 30.0,
        # _bias_ok 之后兜底默认关闭（14:33:31 那次 53→85 就是它干的），但完全关死
        # 会死锁（14:42 那轮）。留一道逃生门：站稳且**连续**失配这么久才放行。
        # 1.5 秒足够跨过「瞬时读偏 2 格」（只持续一两帧）和落地抖动。
        "bias_rescue_sec": 1.5,
        # 站立容差（世界 px）。单帧误差来源：黄点落整数网格 ±8、offset 整数峰 ±8、
        # 抛物线插值后 ±1.6，合计 ≈ ±18。
        # 2026-12-10 40 → 22 → 28（两次）。40 的问题不是「容差太大放进了噪声」，
        # 而是它比**平台层距**还大：遗迹之墓4 的 P5(-4)/P6(-29) 只差 25px，
        # 黄点一格 16.09px，40 等于允许两格半误差，nearest_platform 取最近时
        # 错的那层经常本来就更近，必然串层。
        # 收到 22 后实跑又发现代价：丢帧从 6.6% 涨到 10.1%（198/1970，兜底 168），
        # 跨层/落地瞬间判 none 明显变多 —— 22 只比一格 16.09 宽 6px，落点稍偏就掉出去。
        # 现在防串层主要交给 snap() 的同层粘滞（hold_pid + 最近层距封顶窗口），
        # 容差放宽到 28：> 一格抖动，仍远小于抓绳误吸的 30~100px。
        # **不能给大**：抓绳时人离下面平台才 30~100px，容差放到 145 就会把正在爬绳的人
        # 按回地面（实跑已撞到：绳底 33、人在 -110，被吸到平台 35）。
        "stand_tol_world": 28.0,
        # 离平台面超过这个距离、且人在绳身中段 → 判爬绳而不是站平台。
        # 留 24 是为了「绳穿过平台、人站在平台边缘」：脚下就是平台面，绳的 y 区间
        # 也覆盖你，这时必须让平台赢。
        "ladder_prefer_world": 24.0,
        "ladder_tol_world": 24.0,
        # 偏移自标定：站在平台上时用「平台面 - 黄点」反推偏移，多帧取中位数。
        # 只改内存里的值，**不写回 config.json** —— 自动改配置跟自动改手绘一样危险。
        "auto_bias": True,
        "auto_min_samples": 24,
        "auto_max_spread_world": 13.0,   # MAD 上限，超过说明样本里混了别的层
        "auto_max_dev_world": 48.0,      # 单帧偏离当前估计超过它就不收
        # bias 在本图「确认」之后，单帧样本与兜底候选能改多少。
        # 22 落在 (16.09, 25) 这个窗口里：黄点一格是 16.09，写 16 会把正常的
        # 一格量化样本（16.09 > 16）误拒；25 是遗迹之墓4 阶梯木板的最小层距
        # —— 吸错一层的残差（25 起）必须拦在门外。
        # 2026-12-10 实跑：黄点 y 偶发读偏 2 格（32px），53 被兜底改成 85，
        # 之后判层全错、A* 每拍给不同起点，plans 4 次耗尽。48 的旧门限放它进来了。
        "bias_locked_tol_world": 22.0,
    },

    # ---------------- L2 主视口（02） ----------------
    "mainview": {
        # §3.1 只给一张切片：h<=50 或 w/h>=1.8 判为「名牌长条」，脚底=名牌顶边；
        # 否则按全身竖框，脚底=底边向上 45px。
        "nametag_template": "assets/templates/player_nametag.png",
        # 2026-12-11：朝向模板（facing_templates）与视觉门限（min_score / min_margin /
        # trap_low / roi_pad / key_bonus）全部删除 —— 视觉通道已移除。
        # 朝向只认发键回执：走位 note_dir / 转身 note_face。
        "facing": {
            # §4.3 手动按键旁路：人手按了方向键就直接翻。仅对人手有效，
            # 板子发的 30ms tap 是否进系统键盘队列未实测，程序自身发键走发键回执。
            "key_immediate": True,
            # §4.3 只在游戏窗口前台时才采信方向键（2026-12-10 补上，原来注释承诺
            # 了 key_focus_only 但代码直接 GetAsyncKeyState，别处按一下就把朝向带偏）
            "key_focus_only": True,
        },
        "attack_lock_sec": 0.45,     # §5.2 挥刀/施法期间锁朝向
        "color_fp": {"hue_tol": 18, "sat_min": 25, "sat_drop": 75,
                     "val_min": 35, "val_drop": 75},
        # §3.3 多部件投票（数值按 1366×768 实机帧标定：自匹配 1.00）
        "part_gate": 0.55,           # 单块响应门槛
        "min_votes": 2,              # 至少两块预测中心重合才认
        "single_gate": 0.80,         # 只剩 full 一块时，它单独过这个分也认
        "vote_radius": 6,            # 中心聚类门限 px
        "part_min_std": 8.0,         # 部件方差低于它没意义（纯色条），直接不做
        "part_min_side": 6,
        # 粗搜尺度：1:1 单块 12.5ms、0.5x 3.3ms、0.45x ≈2.6ms，精检再回原图小 ROI。
        # 0.4 也够用但更小的名牌（36x20→14x8）会把形状细节抹平，取 0.45 折中。
        "coarse_scale": 0.45,
        "fine_pad": 8,
        # 【已弃用，2026-11-30】原为「底色占比硬门」，属 02 §3.4 之外的补丁。
        # 本客户端名字牌半透明，底色随背景变（木屋 H20 vs 模板 H45），
        # 会把牌子分 0.90 的真候选毙掉。现按文档改为只进代价函数（w_color），
        # 这里保留键仅为兼容旧配置，代码不再读它做判据。
        "color_min": 0.30,
        # §3.4 代价 = w_score*(1-模板分) + w_color*(1-底色占比) + w_center*离中心
        # 【2026-11-30 按文档重标定】文档只给公式、没给系数与门限，这几个是实测选的：
        #  · w_color=0：本客户端名字牌半透明，底色 = 身后场景（草地 H45 / 木屋 H20），
        #    真牌子底色占比实测只有 0.02，与假候选（0.00~0.06）无法区分，这一项已无信息量。
        #  · 权重并到分数项：等效门限「整块名牌 CCOEFF ≥ 0.71」，实测真牌子 0.90~1.00、
        #    画面里其它候选 0.17~0.31，分隔干净。
        # w_center 仍只当平票先验，不是「人在画面中心」的假设（地图边缘镜头会夹住）。
        "cost": {"w_score": 0.85, "w_color": 0.0, "w_center": 0.15, "max": 0.25},
        "char_w_ratio": 0.45,        # §3.1 的身体框宽度系数，只用于画框/朝向 ROI
        # 【已弃用，2026-12-01】攻击盒不再读死值，改由 core/skills.py 按所选技能算。
        # 保留键只为兼容旧 config.json；代码只在 skills 表缺失时回落这几个数。
        "attack_box": {
            "reach_x": 240, "reach_y_up": 140, "reach_y_down": 140,
            "behind_x": 40, "skirmish": 60,
        },
    },

    # ---------------- 技能范围（02 §6.1 的 reach_x/reach_y 真实来源） ----------------
    # 文档 02 §6.1 给的是「普通近战 240 / 魔法 400」这类经验值，对具体技能不准。
    # 真实范围来自解包技能数据的 `lt` / `rb` 判定框（原点=脚底，x 负=面朝方向），
    # tools/build_skills.py 落库到 assets/skills.json，**数值就是画面 px**
    # （100% 缩放 1:1），运行时不再乘任何系数。
    #
    # 2026-12-03 删掉 game_scale（原 2.0）和 ry_factor（原 0.72）：
    #   数据本身就是画面 px，乘系数是把「蜗牛投掷术弹道 270px」的误标定带进所有技能；
    #   纵向也不再用「身位倍数」，改为每条技能按判定框 up/down 直接存。
    "skills": {
        "active": "melee",       # 技能ID；melee=近战通用 / ranged=远程通用
        "path": "",              # 空 = assets/skills.json
        # 库读不到时的最后兜底（= 近战实测口径，别指望它准）
        "default_rx": 95,
        "default_up": 60,        # ≤65 卡同层，避免把相邻平台的怪判成能打
        "default_down": 20,
    },

    # ---------------- L2 怪物识别（03 §4 粗精双级） ----------------
    # 参数按既定方案：0.6x 粗检 / gate 0.55 / 精检三档 0.9-1.0-1.1 / fine 0.75，
    # 由 NMS 0.35 合并多尺度重叠框（03 §4.2 唯一硬性要求）。阈值留作实测再调。
    #
    # 对照基准（1366×768 实机帧 logs/mapgrab_full.png，159 只旧模板）：
    #   0.6x 全库最高峰 0.477，0.45x 是 0.436 → gate 0.55 时本帧 0 候选
    #   精检真怪 CCORR 0.63~0.70 → fine 0.75 时同样 0 只
    #   粗检 gate 0.35 时只剩 4 个候选；NMS0.35 能把 198 个压到 49 个
    "mobdetect": {
        # 检测后端已固定为 YOLO（core/yolo_matcher.py，2026-12-11）。模板金字塔那条
        # 兜底已删除：它会在模型缺失/配置漂移时静默降级成慢后端，实机只表现为
        # 「框变慢变少」，没有任何报错线索。下面 coarse_*/verify_*/fine_*/scales/
        # mirror_blocks/subpixel 一组参数只被 core/matcher.py（离线探针对照）读取，
        # 实机链路一律不读 —— 调它们对实机不会有任何反应。
        # 0.6x 是 03 §4 的方案值（用户要求与文档保持一致，不用 0.8x 折中）。
        # 代价：降采样直接吃分。同一只红蜗牛 f03 原图 0.590 / 0.8x 0.524 / 0.6x 0.512，
        # 所以 0.6x 下 gate 必须相应下调才可能出怪（实测见 tools/probe_detect.py 输出）。
        "coarse_scale": 0.6,
        "coarse_gate": 0.55,         # 单只怪自己的粗检响应门槛（分数不可跨怪比较）
                                     # 0.55 → 0.40（12-01 实机）→ 0.55：粗检补了图像侧
                                     # 局部零均值后分数整体上移，按新分布重新标定
        "coarse_mask": True,         # 03 §8.3：matchTemplate 必传 Alpha 掩膜
        "coarse_topk": 3,            # 同一只怪最多出几个候选框（同屏多只同类怪）
        "peak_min_dist": 10,         # 粗检图上峰间最小距离，防同一只怪出多个峰
        # 0.28 → 0.42（2026-12-10，用户同意）：实机 24 个候选**全部**过验（24/24），
        # 这道「便宜的快筛」等于没开，17 个假候选被放进精检白跑一遍（精检是候选数 ×
        # 每候选 12~24 块 × 三档，24 候选时 150ms+）。0.42 实测：候选 24→18、
        # 精检 156→124ms、**命中只数 5→5 不变**（5 次采样）。再往上 0.50 开始漏怪
        # （命中 5→4）、0.58 砍到 2 只，所以 0.42 是这一步的止损位。
        "verify_gate": 0.42,         # 第三级彩色验证的 CCORR 下限（快筛，不放行就没必要精检）
        "verify_blocks": 4,          # 验证用几块代表帧（按填充率排；绿水灵第 4 块才覆盖横躺姿态）
        "fine_gate": 0.65,           # 精检 CCORR 门槛（唯一判据）
                                     # 0.75 → 0.60 → 0.65：精检补了图像侧局部零均值，
                                     # 真怪位普遍 0.82~0.98，假框集中在 0.60~0.65
        "score_floor": 0.15,         # CCORR 下限，只防「纯色区域相关性退化」的假高
        "scales": [0.9, 1.0, 1.1],   # 精检层三档；三档框全部产出，统一交 NMS 0.35 合并
        # 03 §4 给精检的定位是「原分辨率精检校准置信度」，不是再搜一遍。
        # 实测（本图 7 种 / live3 帧）：24 候选 × 3 档 × 12~24 块 = 精检 629ms，
        # 而 1.0 全帧出框后，0.9/1.1 只是补「大小差一档」的边缘情况。
        # 所以主档（最接近 1.0 的那档）跑全帧，其余档只跑前 fine_probe_blocks 块；
        # 主档都没过 fine_gate 的候选直接放弃（整只都不像，缩放两档基本也不会过）。
        "fine_probe_blocks": 4,
        "nms_iou": 0.35,             # 03 §4.2 硬性阈值
        # 03 §4.2 原文讲的是「同一只怪物身上」的重叠框，语义是同目标去重，不是跨类压制。
        # 跨类压制有实际代价：实测红蜗牛 0.621 / 蓝蜗牛 0.619 只差 0.002，按分排序等于
        # 抛硬币，蓝蜗牛必丢；而精检层其实分得开（蓝蜗牛自己 0.633 vs 红模板测同位置
        # 0.519）。所以只在同类内抑制，跨类的交给精检分和 MOT 关联去判。
        "nms_same_class": True,
        "subpixel": True,            # 03 §4：峰值邻域抛物面拟合，给亚像素中心
        # 模板水平镜像增广（粗检 + 精检都做）。WZ 里每个动作只存一个朝向，游戏渲染
        # 另一侧靠像素翻转，所以镜像不是虚构姿态。实测 1366 帧红蜗牛 3 峰 → 11 峰、
        # 绿水灵 3 → 4。代价：粗检模板数翻倍（本图 7 只 55ms → 约 110ms），精检块数翻倍。
        "mirror_blocks": True,
        "workers": 4,                # matchTemplate 释放 GIL，实测 159 只 616ms→4线程195ms
        "scale": 1.0,                # 全局模板缩放校准（本客户端 1:1，文档 §8.1 的 1.41 不适用）
        "exclude_ui": True,          # 03 §4.1：小地图/血条/快捷栏置零（粗检 + 精检都乘）
        "exclude_rects": [           # 相对画面比例 (x0,y0,x1,y1)
            # 小地图面板。原值 0.22/0.36 在 1366x768 下是 x<300、y<276，而真面板只到
            # x<131、y<189 —— 框大了一倍多，把左上平台那只绿水灵（峰在 212,104）连
            # 同一整片场景一起置零。按实测收到 0.10/0.25。
            [0.00, 0.00, 0.10, 0.25],
            [0.00, 0.90, 1.00, 1.00],
        ],
        "max_tpl_ratio": 0.5,        # 模板超过搜索区这个比例就跳过（大 BOSS 图集块）
        "roi_pad": 0.30,             # 精检 ROI 相对模板的外扩比例（容忍粗检定位误差）
    },

    # ---------------- YOLO 检测后端（mobdetect.backend="yolo" 时才读） ----------------
    # 数据集：套件 WZ_YOLO_Generator 的 --cli（直接读 Unity 客户端
    #         `D:\冒险岛online\mxdclassic`），地图 104040000 射手训练场Ⅰ + 101030404 东部岩山Ⅴ，
    #         10 类，3600 张，再经 tools/pet/paste_pets.py 贴雪犬（不标注负样本）。
    # 训练：  tools/train_yolo.py（--data 指向套件产出的 data.yaml，训完自动拷 .pt + classes.json）
    # 对拍：  tools/probe_yolo.py（同一批帧跑前后端，比命中数/框 IoU/单批耗时）
    "yolo": {
        "weights": os.path.join(ROOT, "models", "mob_wz_v7.pt"),
        # class_id → mob_id 的唯一真值，跟权重一起由 train_yolo.py 复制。
        # 不为 None 时优先读它，否则用 <权重同名>.classes.json
        "classes": os.path.join(ROOT, "models", "mob_wz_v7.classes.json"),
        # 960 而不是 640：本图怪 34~64px，1366 宽缩到 640 后只剩 16~30px，
        # 小目标会漏。960 时 24~45px。实测速度见 probe_yolo 报告。
        "imgsz": 960,
        "conf": 0.25,                # 分数下限（YOLO11 输出已过 sigmoid，无 objectness）
        "iou": 0.45,                 # 同类内 NMS 的 IoU 阈值（跨类不互压）
        "max_det": 64,               # 单帧最多出多少框（满屏 20 只怪 × 余量）
        # auto / cpu / dml / cuda。auto 会在 DML→CUDA→CPU 里挑第一个可用的。
        # 本机当前 onnxruntime 只有 CPU EP，auto 会落到 CPU（实测见 report）。
        "provider": "auto",
        # ---- 第二路：主角色三方向（2026-12-12 方案 A，**旁路只读**）----------
        # 独立权重、独立类别表，跟上面 10 类 mob_wz_v7 **毫无关系**：
        # player_dir_v1 是 5 类（斧木妖/黑斧木妖/主角色_左/_右/_中），类号 2/3/4
        # 才是方向。yolo_matcher 按名字认类，不硬编码类号。
        # 当前阶段只把结果喂给 FacingEngine.note_visual() 记一致率，**不改朝向**；
        # 一致率 ≥85% 再谈接管 arbitrate()（那一步单独改，风险不同）。
        # 关掉（False）= 连这个模型都不加载，行为与改造前完全一致。
        "player_dir_enable": False,
        "player_dir_weights": os.path.join(ROOT, "models", "player_dir_v1.pt"),
        # ROI 边长：实测 256/320/480 都是 ~10.4ms（固定调度开销），取中间值；
        # 再大只会多算背景，因为主角色本体名义尺寸 27×39。
        "player_dir_imgsz": 320,
        "player_dir_conf": 0.25,
    },

    # ---------------- L3 MOT（03 §5~§7） ----------------
    # 文档基数是 60fps；本机 10~20fps，凡是「秒」的门限都按帧率换算了（注释里写明）。
    "mot": {
        "assoc_dist": 65.0,          # §5.2 观测关联中心距离门限 px（配 shift 补偿才成立）
        "assoc_iou": 0.05,           # 距离不够近时用 IoU 兜（怪小、速度快时距离会超门限）
        # §5.3 原文 0.12s ≈ 60fps 的 7 帧。本机 10fps 下一帧就是 0.1s，
        # 0.12s 会让漏一帧就删轨迹 → track_id 狂跳、锁敌永远保不住。
        # 取 0.35s ≈ 3~5 帧，刚好扛住受击闪白（约 0.2s）+ 一两帧漏检。
        # 注意：buffer_adaptive 打开时它退化为**下限**（见 buffer_frames）。
        "buffer_sec": 0.35,
        # 自适应缓冲（文档外，用户 2026-12-01 同意）：
        # 缓冲 = buffer_frames × 实测检测间隔，且不低于 buffer_sec。
        # 起因：精检提速后检测 271ms/次（3.7Hz），固定 0.35s 只剩 1.3 帧，
        # 连漏 2 次就删轨迹。以后检测耗时再变（加粗检帧/换机器）不用再手调。
        "buffer_adaptive": True,
        "buffer_frames": 3.0,       # 缓冲折合几个检测周期
        "max_misses": 3,             # 连续完整扫描漏检上限（§5.3，只在全扫时累加）
        "min_hits": 1,               # 起号即用；>1 会漏掉刚进屏的怪
        "ema_alpha": 0.65,           # 速度 EMA（§5.2 系数）
        "pos_alpha": 0.75,           # 位置 EMA
        "vel_decay": 3.0,            # 阻尼
        "vel_floor": 0.2,
        # §6 攻击判定硬超时：这么久没有真实观测就不许打。
        # 0.50 → 0.30（2026-12-03）：怪被打死/受击闪白漏检后，轨迹靠速度外推还能
        # 维持 0.5s「可打」，最后那 0.3~0.5s 会对着空气补 1~2 刀（用户实测空挥）。
        # 0.30 仍能扛住闪白（~0.2s）+ 一帧漏检，不会把活怪误判成死。
        #
        # **0.80 → 0.50（2026-12-11 用户拍板「少打但每刀作数」）**。
        #
        # 0.80 是给 3Hz 慢批写的：当年单批 257~536ms，观测到手时 obs_age 就
        # 240~500ms，门控放到 0.30 会让「陈旧」占比飙到 54%、整批选不出怪。
        # 2026-12-11 实测 YOLO 已经跑到 **20Hz**（`[怪] 2s 39~51 批`，延迟中位
        # 68ms），一整局 882 刀里出手时 obs_age 的 p50 是 0.38s、25% 落在
        # 0.5~0.8s —— 那段不是批次延迟，是**怪早没了、锚点全靠速度外推**，
        # 52% 的刀之后 2s 内立刻打出「[打击] 出框」。这就是空挥的主体。
        # 0.50 = 文档 03 §6.2 原值，20Hz 下已够扛十来批抖动。
        # 如果以后又遇到慢批（换了扫怪更多的图），先把检测周期压回去，
        # **不要**再把这里放大 —— 放大等价于允许对尸体挥刀。
        "attack_max_age": 0.50,
        "attack_max_misses": 20,     # §6 最大容忍连续漏检
        # §7.2 锁定保持窗口。0.15 → 0.6（2026-12-03）：12fps 下 0.15s 只够 1~2 帧，
        # 进 ATTACKING 后下一拍就换目标 → can_reach 失败 → 出框退出，打不出去。
        # 0.6s ≈ 7 帧；怪被打死（漏检变陈旧）或自己走出攻击盒时立刻释放，不空等。
        "hold_sec": 0.6,
    },

    # ---------------- L3 拓扑（04） ----------------
    "platform": {
        "vertical_eps": 2,           # |x2-x1| < 此值视为侧墙，不参与平台
        "merge_dy": 12,              # 同层合并高差
        "merge_gap": 20,             # 同层合并水平缝隙
    },
    "action_edges": {
        "down": {"overlap_trim": 15, "overlap_min": 20, "dy": [50, 600], "cost_base": 1.0, "cost_dy": 400.0},
        # rise_max 文档（04 §4.2）给 115，2026-12-02 用内存真值实测只有 76~78（9 次真跳）。
        # 代码里留文档值当参照，config.json 覆盖成 76 —— 115 会连出「看着能跳其实上不去」的边。
        # 注意别压到 62：P1(215)→P2(150) 落差 65px 实测能跳，压到 62 这条边会消失。
        "jump": {"run_max": 280, "rise_max": 115,
                 "takeoff_right": [35, 10], "takeoff_left": [10, 35]},
        # bottom_tol 文档写 35，实测绳底端离地 42~95px（游戏里绳下端本来就悬空一段），
        # 35 只连上 6/44 把绳。放到 80 后 38/44 可用，剩下 6 把是真的悬空绳（顶或底没平台）。
        "climb": {"bottom_tol": 80, "top_tol": [-20, 40], "up_base": 2.0, "up_len": 80.0,
                  "down_base": 1.5, "down_len": 100.0,
                  # 梯子抓取轴偏移（**文档外补丁**，默认空 = 不偏）：键 "mapid:ladder_id"
                  # → 像素偏移（负 = 轴心在 WZ x 左边）。宽梯子的贴图 x 可能落在右立柱，
                  # 轴心得往左补半个梯宽；绳索细，不用补。
                  # 依据（2026-12-10 遗迹之墓4 L2 x=-264，梯宽 ~44px）：从右横扫 6/6 中、
                  # 原地垂直 0/8、从左横扫 0/1；几何左右对称，只有「轴不在 WZ x 上」能解释。
                  # 必须逐根标定（tools/probe_ladder_axis.py），没标到的一律 0，不许全局硬加。
                  "ladder_dx": {}},
        # JUMP_UP 是**文档外补充边**（04 §4.2 只有左右平跳）。原因：有些小平台就在源平台
        # 正上方、横向完全重叠，左右跳的起跳门控锁在平台边缘，这类平台永远没有入边、
        # 上不去（三叉路 P97 就是）。原地跳上去代价比跑跳高，所以 base 给 1.4s。
        # 起跳点上方必须无遮挡（中间有平台就跳过），否则会撞在半空。
        "jump_up": {"enable": True, "overlap_min": 30, "cost_base": 1.4, "cost_rise": 0.4},
        "penalty_sec": 50.0,         # 失败边惩罚
    },
    # heuristic_speed：A* 启发式的等效速度上限。文档用 125（走速），但下跳边 cost 里
    # 含 ΔY/400，也就是垂直方向实际有 400px/s，用 125 会高估代价、A* 退化成贪心。
    # 400 = 「任何动作都不会更快」的保守上界，保证 h 恒为低估；设 0 则退化成纯 Dijkstra。
    "pathfind": {"walk_speed": 70.0, "heuristic_speed": 400.0},   # 125 是 01 §7.1 的理论值，2026-12-02 实测 68

    # 04 §6 换图执行层（core/travel.py）
    "travel": {
        "wait_map_sec": 8.0,      # 按 Up 后等 OCR 确认换图的最长时间
        "leg_timeout_sec": 60.0,  # 单段（图内导航+走门）上限
        "max_legs": 12,           # 一次 travel 最多执行几段，防路径异常时无限跳
    },

    # 04 §7 航点回放（core/waypoint.py WaypointPlayer）
    "waypoint": {
        "wait_sec": 1.0,          # WAIT 点没有下一个点时的默认停留
        "walk_tolerance": 18,     # 回放走位容差（05 §4.1 的值）
    },

    # ---------------- 测谎小游戏（阶段 0/S1） ----------------
    "lie": {
        # 模板目录：测谎弹窗的 chrome / pre_notice / crosshair 等 PNG。
        # 来源是北斗仿真端 `D:\BeiDou_Shapes_v4_Release\shapes_sim_assets`，
        # 不是冒险岛解包资源。留空则用 core/lie.py 里的 DEFAULT_ASSETS。
        "assets_dir": "",
    },

    # ---------------- L4 巡逻与战斗（05） ----------------
    "patrol": {
        "verify_sec": [0.2, 0.4],
        # 05 §2.2 原文「驻留 3~8 秒」。用户 2026-12-02 拆成两条出口：
        #   empty_sec：视野连续这么久没有新鲜怪 → 立刻换站（空台秒切）；
        #   dwell_max：有怪 / 判据没稳时最多等这么久 → 强制换站（防卡角怪拖死）。
        "empty_sec": 0.35,
        "dwell_max": 8.0,
        # 扫屏（宽台先走远端再回中心）。宽度 < sweep_min_w 的台子不扫，只回中心。
        # 刻意不用「屏幕视野宽」做判据：画面px:世界px 没标定过。
        "sweep_min_w": 320.0,
        # 实际边距 = **当前技能前向射程**（2026-12-03 用户「安全距离留一个攻击
        # 距离的空间」「安全边距为我脚本当前选取的技能的范围」）。近战 95 停 95px、
        # 远程 260 停 260px，平台最边上的怪刚好还在盒里。这里只是技能库读不到时的
        # 兜底下限，不再和射程取 max。
        "sweep_edge": 40.0,           # 仅技能库缺失时的兜底边距
        "sweep_tol": 18.0,            # 到点容差，与 walk_to_x 的默认容差同口径
        "sweep_step": 150.0,          # 每 tick 最多走这么远，再回状态机（别阻塞太久）
        "platforms": [],              # 用户勾选的平台 id
        # 战斗模式（用户 2026-12-01 定）：
        #   hold     定点守桩（世界坐标 + 半径；偏离先回位，路上一律不打）
        #   platform 勾选平台闭环巡逻（04 §5.2）
        #   full     全图巡逻（= 把本图所有平台当成勾选集合，文档没这个概念）
        # 默认 platform：与改动前行为一致（不勾平台就原地），避免默认值偷偷改语义。
        "mode": "platform",
        "hold": {
            # 一个身位宽（画面 px）。来源 mainview 的 char_w = 牌宽×0.45（现役牌子算出 38）。
            # 战斗层拿不到 detector，所以在这里落一份常量；换角色/换牌子后要跟着改。
            "body_w": 38,
            # 定点系数 k：半径 = k × 一个身位宽（char_w=38px）。1.0 = 前后各 38px。
            # 用户 2026-12-01：不设上限，填多大走多大。
            "k": 1.0,
            # 回位容差 = 半径 × tol_ratio（滞回：偏离用 R，回位收到圈内更紧处才停，
            # 否则停在圈边轻微一漂就又触发回位，来回抽）。
            "tol_ratio": 0.3,
            # 容差下限。实测走速只有 60~92px/s、走位闭环容差 <16px 会左右摆动，
            # 所以 k=1.0 时 0.3R=11px 不可用，抬到这个下限（仍有 38-16=22px 滞回带）。
            "min_tol": 16,
            "timeout_sec": 3.5,       # 单次回位超时，超了交给上层判卡死
            "dir": "",                # 桩位文件目录（空 = data/routes）
        },
    },
    "combat": {
        "attack_key": "ctrl",
        "jump_key": "alt",           # 左侧 Alt（用户 2026-11-30 确认）
        "pickup_key": "z",
        "attack_delay": 0.35,        # 技能后摇（近战双手剑 450~500ms 自己调）
        # 转身后等多久再按攻击键。原来写死 0.04s，客户端转身动作没播完就吃到攻击键
        # → 背对着怪挥（2026-12-10 用户实测）。0.07 ≈ 两帧 @30fps。
        "turn_wait": 0.07,
        # 攻击模式（2026-12-12）：`tap` = 每刀一个原子 PRESS（05 §5.2 原行为）；
        # `hold` = 按住攻击键让客户端自己连砍，脚本侧 0ms 干预（文档外补丁）。
        #
        # **默认 hold**（2026-12-12 用户拍板）：理由是拟人 —— 真人打怪就是按住不放，
        # 而不是每 0.35s 敲一下键。实机已验过「客户端按住会自己连击」（1.9s 只发
        # 1 条 KD、挥 3 刀），前提成立。
        # 已知代价：hold 的节奏 0.63~0.75s/刀，比 tap（0.36~0.44s/刀）慢 40~70%
        # —— 客户端按住时它要等动作完整播完再加一个输入采样延迟，而 tap 卡在动作
        # 末尾补一刀恰好踩在它最宽容的时刻。用户明确选择拟人优先，接受这个速度。
        # hold 下 `attack_delay` 不再参与节奏（起手后不设冷却），只留失败重试的 0.05s；
        # `facing_lock_sec` 每拍都刷，不是只在续命时刷。
        "attack_mode": "hold",
        # 看门狗续命周期（秒）。固件 `code.py` 里 `WATCHDOG = 2.0`：超过 2 秒收不到
        # 任何命令就 `release_all()` 把按下的键全松。0.45 远小于 2.0，且 `KD` 幂等
        # （重发只刷新固件的 last_cmd，不会造成重复按键）。
        "hold_refresh_sec": 0.45,
        # 连续几拍「盒内没怪」才松键。**1 = 当拍就松**（2026-12-12 用户要求：
        # 「怪物死亡 / 攻击盒内没有怪物，就立即松开」）。若实机发现目标框单帧抖动
        # 导致反复断按（日志里 `断按` 高、`缺帧退态` 高），把它调成 2~3（50~75ms）
        # 就能抗抖 —— 这一项就是为这个场景留的旋钮。
        "hold_miss_frames": 1,
        # 起手后这么久之内不因「出盒」退态。**0 = 不做保护**，与 `hold_miss_frames=1`
        # 的「立即松」保持一致。只有把 `hold_miss_frames` 调大、又想额外防起手首帧
        # 锚点微抖时才把它设成 0.10~0.12。
        "hold_protect_sec": 0.0,
        # ---- 位置安全门（2026-12-12 用户要求）--------------------------------
        # 一直按住攻击键时，人被怪撞出定点范围 / 被顶到平台边缘掉下去，脚本还在
        # 原地挥刀 = 木桩。所以位置越界时**先松手走位**，优先级高于「盒里有怪」。
        #
        # 两个阈值必须成对（`*_break` 触发 / `*_resume` 解除）：单阈值会在边界线上
        # 鬼畜（顶出 1px → 松手 → 走回 1px → 又按住）。回位要走到内圈才重新开打。
        # 定点：偏离桩位 > 120px 松手，回到 ≤ 60px 内才允许重新按。
        # （60 大于 `patrol.hold` 的回位半径 38px，所以人一定先进回位圈。
        #  两个数都用**世界坐标**，与 anchor.x 同口径。）
        "hold_drift_break": 120.0,
        "hold_drift_resume": 60.0,
        # 平台：离平台左右边不足阈值就松手，拉回到 resume 之外才恢复。
        # 平台边界取 `topo` 节点的 `x_min/x_max`（世界坐标）。
        #
        # **150 是上限，不是绝对值**（2026-12-12 用户拍板 150/200 后定的口径）。
        # 本图 24 个平台里 20 个宽度 ≤ 290px，中心离边只有 ≤145px —— 直接按 150
        # 判「临边」会让那些台**永远不安全、永远不攻击**。所以实际生效值按平台宽
        # 等比收缩（`combat._edge_limits`）：
        #   eff_break = min(150, 0.30 × 宽)   eff_resume = min(200, 0.45 × 宽)
        # 0.45 保证平台中心一定算「安全」，不会出现「站中间也被判临边」。
        # 代进本图：54px→16/24，136px→41/61，345px→103/155，1187px 以上跑满 150/200。
        # 价格：三个大台的两端 150px 内不再接敌（射程 95 < 150），贴边的怪不打。
        "hold_edge_break": 150.0,
        "hold_edge_resume": 200.0,
        # 补刀驻留（attack_hold_sec / attack_hold_dx / attack_hold_dy）**已删**
        # （2026-12-11 用户拍板）：那是为 3Hz 慢批兜「打一下就走开」写的，一局 882 刀
        # 里只命中 27 刀（3%），而且「怪已死、锚点外推贴边」时它会把刀补在空气上。
        # 检测现在 20Hz，目标在「新鲜/过期」之间抖的前提已经消失；真出现走开再加回。
        "facing_turn_tap": 0.03,     # 转身轻点方向键时长
        # 挥刀期间锁朝向（FacingEngine → current_facing）。**0.45 → 0.30**
        # （2026-12-11）：0.45 > attack_delay 0.35，下一刀时锁还没过期 →
        # `ws.facing` 还是**上一刀**的方向 → attack_rect 画在旧侧 → 每刀误判
        # 一次 needs_turn，还多等 70ms 转身。锁只要覆盖本刀动作期，不该跨刀。
        "facing_lock_sec": 0.30,
        # 逼近的到位容差（世界 px）。80 太大会让「走到离怪 80px 就停」每拍重算、
        # 永远不靠近；真正的停止条件是怪进攻击框（interrupt），这里只防踩到怪。
        "approach_tolerance": 12,
        # 逼近时停在怪前方多少 px（2026-12-03）。停止仍靠 interrupt，这个数只防
        # 「检测晚一拍（~80ms）就撞到怪身上」。60 远小于 reach_x=130，不影响打断。
        "approach_stop": 60.0,
        "stuck": {"dx": 12, "dy": 12, "sec": 3.5, "climb_sec": 2.0, "edge_fail": 2},
        "walk": {"tolerance": 18, "timeout": 3.5, "safe_margin": 25, "duty_scale": 0.4,
                 "period": 0.01},
        "interrupt_check_ms": 10,
        # 跑跳接力（05 §4.2）：保方向 → 20ms 进奔跑 → Alt 按 60ms
        "jump": {"run_delay": 0.02, "hold": 0.06, "land_wait": 0.85, "nudge": 0.04},
        # 平台下跳（05 §4.3）：Down 稳定按住 → Alt → 松 Down → 等下落 ≥40px
        "down_jump": {"hold_down": 0.06, "hold_alt": 0.08, "gap": 0.08,
                      "drop_min": 40, "timeout": 1.2},
        # 梯绳：对齐（走完等停稳再复核，见 motion._settle_x）→ **起跳**抓绳
        #       （本图 8 根绳尾全部悬空 34~72px，站着按上够不着）
        #       → 等落定看 Y 是否明显高于起点 → 每 100ms 看 Y 递减 → 顶部翻越
        # climb.grab_lead：**起跳前先按住 ↑ 的提前量**（2026-12-10 用户明确：
        #   抓绳要在起跳之前就按上）。原来 0.03s 只够 2 帧 @60fps，串口拟人延时
        #   （random_delay_ms 最多 8ms）一叠加，游戏可能还没把 up 认成「按着」就
        #   收到了 jump —— 跳起来才按上的话，人在空中撞到绳也挂不住。
        #   用户拍板 0.5s（30 帧），代价是每条 CLIMB 多 0.5s。
        #   **只用于原地垂直抓**：斜跳时人正带着方向键冲线，等 0.5s 会自己跑过
        #   起跳线，所以那条路单独用 diag_grab_lead（见下）。
        "climb": {"align_tol": 8, "align_scale": 0.4, "grab_lead": 0.5,
                  "diag_grab_lead": 0.12,
                  "jump_tap": 0.05, "confirm_sec": 1.1, "grab_min_drop": 8.0,
                  # grab_retry=0：原地重试位置/朝向/时机全一样，实测等于跳两遍同一个坑
                  "grab_retry": 0, "check_sec": 0.1, "climb_timeout": 8.0,
                  # 半路停滞（擦边吸附：贴住梯身但不爬）时「松键重按」的救援次数
                  # 与松手时长。17:10 实测：斜跳撞上后 y 停在 106/110 不动，
                  # 0.5s 就被判脱绳，其实重按一次 ↑ 就能挂实。
                  "stuck_retry": 1, "stuck_relead": 0.12,
                  # 到顶后按住 up 的时长（客户端自己抬上台面）+ 验收容差
                  "top_hold_sec": 0.45, "top_land_sec": 0.45, "top_land_tol": 12.0,
                  # 到顶/脱绳停顿判定 + 斜跳抓绳（diag_grab=False 退回垂直抓绳）
                  # diag_lead 是视觉口径：过线检测会冲过头 ~12px，而真值需要
                  # ≈ hang*0.44（L4 悬空 72→32px，x=336 悬空 42→18~30px），故取 45。
                  # 但固定 45 对「悬空只有 26px」的梯子（遗迹之墓4 L2）就太远了：
                  # 现在改成 lead = clamp(hang*lead_hang_k + lead_pad, lead_min, lead_max)，
                  # 传不到 hang 时才退回 diag_lead。
                  "stall_sec": 0.45, "diag_grab": True,
                  "diag_lead": 45.0, "diag_release_sec": 0.30,
                  "lead_hang_k": 0.44, "lead_pad": 12.0,
                  "lead_min": 18.0, "lead_max": 60.0},
        "tick_hz": 40,
    },
}


def _deep_merge(base: dict, over: dict) -> dict:
    """深合并：配置文件只写想改的键，其余保持默认（老配置免迁移）。"""
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


_cfg: dict | None = None


def load(path: str = "") -> dict:
    global _cfg
    p = path or CONF_FILE
    over = {}
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                over = json.load(f) or {}
        except Exception:
            over = {}
    _cfg = _deep_merge(DEFAULTS, over)
    return _cfg


def get() -> dict:
    global _cfg
    if _cfg is None:
        _cfg = _deep_merge(DEFAULTS, {})
    return _cfg


def save(cfg: dict, path: str = "") -> None:
    p = path or CONF_FILE
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def asset(*parts: str) -> str:
    """拼资源路径（指向旧项目 assets）。"""
    return os.path.join(get()["assets"], *parts)


def ensure_dirs() -> None:
    for d in (LOGS, os.path.join(ROOT, "templates")):
        os.makedirs(d, exist_ok=True)
