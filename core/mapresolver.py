"""00 §1 B4 地图识别（MapResolver）。

文档原文给这个模块两件事：「RapidOCR 地图名解析 / 怪物数据映射」。
这里只做第一件，而且是它唯一能确定给出答案的那一件：

    小地图标题栏文字  --OCR-->  字符串  --查字库-->  map_id

第二件（map_id → 怪物种类）不归 OCR，归 mapdata：`life` 节点只取怪物 `id`，
`x / y / fh / rx0 / rx1` 全部丢掉（刷新点数据任何情况不用）。

三条硬规矩
----------
1. **不猜。** 字库查不到就是 None，上层沿用旧图。认错图比不认图更糟：
   加载了错的 foothold，世界坐标会吸附到不存在的平台面上，直接走下崖。
2. **要防抖。** 同一 ID 连续多次才切换。OCR 偶发会把"三叉路"认成邻图的名字。
3. **不许阻塞视觉线程。** 实测单次 OCR 200~240ms（小图也一样，是模型固定开销），
   必须丢帧异步跑：视觉线程只调 `submit()`，结果走 `result()` / `mapid`。

为什么要放大 3 倍是**错**的
--------------------------
实测（PIL 渲染 11px 中文 + rapidocr_onnxruntime）：
    11px 1x  金银岛 0.62 / 三叉路 0.75   191ms
    11px 3x  金银岛 0.75 / 三叉路 0.66   188ms
放大既不更快也不更准，默认 1x。`scale` 留着，万一换分辨率再说。
"""

import difflib
import queue
import threading
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import mapdata

# 比较用的归一：两侧都过一遍，避免全角括号/罗马数字/空格把同一张图拆成两个 key。
_FULLWIDTH_MAP = {
    "（": "(", "）": ")", "　": "", "・": "", "·": "", "．": ".",
    "－": "-", "／": "/", "：": ":", "；": ";", "，": ",",
}
_ROMAN = str.maketrans("ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ", "1234567890")

# 末尾的 ASCII 罗马数字（OCR 把 Ⅴ 读成 V 的兜底）。
#
# 实测（2026-12-12，用户走进东部岩山Ⅴ）：OCR 每帧都读出「东部岩山V」——
# 大写 ASCII V，和小地图标题里的 Ⅴ 视觉上是同一个字形，模型必然这么认。
# 而 `_ROMAN` 只映射 Unicode 罗马数字，归一结果是 `东部岩山V`，库里是
# `东部岩山5` → 精确匹配不中、`family_of` 也缩不出族（两者 startswith 不成立）
# → 指纹全库扫也够不到 0.55，表现成**整张图"识别不出来"**、日志只刷「未命中」。
#
# 只转**末尾**的 Roman 串：名字中间的 I/V/X 一律不动，避免把英文名改坏。
# 库里另有 12 张图名字本身就是 ASCII 罗马数字（废都森林I / 森林迷宫V …），
# 转换后与阿拉伯数字/Unicode 版本零撞车（332 张全库实测）。
# 先长后短，否则 III 会先被 I 吃掉。
_ROMAN_TAIL = (
    ("VIII", 8), ("VII", 7), ("XII", 12), ("III", 3), ("XI", 11), ("VI", 6),
    ("IV", 4), ("IX", 9), ("II", 2), ("V", 5), ("X", 10), ("I", 1),
)

# OCR 把尾部的罗马数字 Ⅰ（或 1）读成的形近字符。
# 实测「射手训练场Ⅰ」在 1x/2x/3x/4x/6x 六种倍数下**全部**读成「射手训练场！」，
# 置信度 0.83~0.84 —— 不是看不清，是模型稳定地认错。这里只用来"砍掉末尾再找主干"，
# 绝不把「！」直接当成「1」（真身可能是Ⅱ/Ⅲ，认错图比不认图更糟）。
# 注意不要放 '1'：OCR 读对的那个 1 必须原样参与精确匹配。
_TAIL_NOISE = "！!|｜¦︱lI"


def norm_name(s: str) -> str:
    """名字归一（只用于比较，不用于显示）。"""
    if not s:
        return ""
    out = []
    for ch in s:
        if ch in _FULLWIDTH_MAP:
            out.append(_FULLWIDTH_MAP[ch])
        elif ch.isspace():
            continue
        elif 0xFF10 <= ord(ch) <= 0xFF19:          # 全角数字
            out.append(chr(ord(ch) - 0xFEE0))
        elif 0xFF21 <= ord(ch) <= 0xFF5A:          # 全角字母
            out.append(chr(ord(ch) - 0xFEE0))
        else:
            out.append(ch)
    s = "".join(out).translate(_ROMAN)
    # 末尾 ASCII 罗马数字 → 阿拉伯数字（见 _ROMAN_TAIL 的说明）。已经 translate
    # 过的名字末尾是数字，不会二次命中；中间位置的 I/V/X 不受影响。
    for tok, n in _ROMAN_TAIL:
        if len(s) > len(tok) and s.endswith(tok):
            return s[:-len(tok)] + str(n)
    return s


class MapResolver:
    """读小地图标题 → map_id。线程安全的最小子集：submit 随便调，result 随便读。"""

    def __init__(self, cfg: Optional[dict] = None, log=None):
        c = (cfg or {}).get("ocr") or {}
        self.enabled = bool(c.get("enabled", True))
        self.band_h = int(c.get("band_h", 64))
        self.band_pad = int(c.get("band_pad", 4))
        self.score_min = float(c.get("score_min", 0.50))
        self.fuzzy_cutoff = float(c.get("fuzzy_cutoff", 0.60))
        self.gap_min = float(c.get("gap_min", 0.05))
        self.vote_first = int(c.get("vote_first", 2))
        self.vote_need = int(c.get("vote_need", 3))
        self.interval_sec = float(c.get("interval_sec", 4.0))
        # 还没认出地图时的重试间隔。太密只是徒增 drop 计数（OCR 单次 200ms，
        # 视觉线程 30fps 每帧都塞必然全是 drop），太疏又让首帧等太久。
        self.interval_cold = float(c.get("interval_cold", 0.5))
        self.scale = float(c.get("scale", 1.0))
        # 小地图指纹（第二证据，见 core/mapfinger.py）：OCR 给不出唯一答案时补位
        self.fp_enabled = bool(c.get("fp_enabled", True))
        self.fp_min = float(c.get("fp_min", 0.55))
        # 第二轨：绝对分偏低但领先度极大时也认（见 _resolve_by_finger 里的实测数据）。
        # 只放宽「有把握的低分」，真正模糊的（领先 < fp_gap）照样被拒。
        self.fp_lo = float(c.get("fp_lo", 0.45))
        self.fp_gap_strong = float(c.get("fp_gap_strong", 0.22))
        self.fp_gap = float(c.get("fp_gap", 0.12))
        self.fp_occl = float(c.get("fp_occl", 0.35))
        self.fp_warn_sec = float(c.get("fp_warn_sec", 10.0))
        self._fp = None
        self._occl_state = ""          # "" 正常 / "occl" 被挡 / "weak" 指纹太弱
        self._occl_t = 0.0
        self._no_box = 0               # 连续拿不到小地图内框的帧数

        self._log = log or (lambda *a, **k: None)

        self._names: Optional[Dict[str, List[int]]] = None   # 归一名 -> [mapid]
        self._disp: Dict[int, str] = {}                      # mapid -> 显示名
        self._engine = None
        self._engine_bad = False

        self._q: "queue.Queue" = queue.Queue(maxsize=1)
        self._th: Optional[threading.Thread] = None
        self._dead = False                    # 线程异常退出后不再重建（否则每帧一个线程）
        self._stop = threading.Event()
        self._lock = threading.Lock()

        self.mapid: Optional[int] = None      # 当前认定（防抖后）
        self.name: str = ""
        self.text: str = ""                   # 最近一次 OCR 原文
        self.score: float = 0.0
        self.how: str = ""                    # exact / fuzzy / none
        self._votes: List[int] = []
        self._last_run = 0.0
        self._last_submit = 0.0
        self.stats = {"submit": 0, "run": 0, "drop": 0, "miss": 0, "ambig": 0, "finger": 0}

    # ------------------------------------------------------------ 字库
    def name_index(self) -> Dict[str, List[int]]:
        """归一地图名 -> [mapid]。重名会给出多个（考验场/异界那 21 张）。"""
        if self._names is not None:
            return self._names
        idx = mapdata._index()          # 与 mapdata.load 共用同一份扫描结果
        names: Dict[str, List[int]] = {}
        disp: Dict[int, str] = {}
        for mid, (_geo, _png, name) in idx.items():
            try:
                m = int(mid)
            except Exception:
                continue
            if not name:
                continue
            disp[m] = name
            names.setdefault(norm_name(name), []).append(m)
        self._names = {k: sorted(v) for k, v in names.items()}
        self._disp = disp
        return self._names

    def known_maps(self) -> int:
        return len(self._disp)

    def display_name(self, mapid: Optional[int]) -> str:
        if mapid is None:
            return ""
        self.name_index()
        return self._disp.get(int(mapid), "")

    # ------------------------------------------------------------ 引擎
    def preload(self) -> bool:
        """启动时在主线程提前建字库 + 初始化 OCR 引擎。

        两个好处：0.2~0.7s 的一次性开销在启动时付掉，视觉循环第一帧就能用；
        而且初始化失败会当场打出来，不会躲在视觉线程里静默失败
        （线程里的异常默认没人看，表现成"submit 一直涨、run 永远是 0"）。

        踩过的坑，记下来免得再走一遍：
        曾经以为是「QThread 里 import rapidocr 报 PyInit_unicodedata」，
        真实原因是测试脚本放在 C:\\Users\\<user>\\AppData\\Local\\Temp，
        那个目录里残留了旧版本的 unicodedata.pyd / _tkinter.pyd，
        脚本所在目录又是 sys.path[0]，于是优先加载了不匹配的 pyd。
        **把脚本放进项目目录跑就正常。** 与 Qt、与线程都无关。
        """
        self.name_index()
        return self._ensure_engine() is not None

    def _ensure_engine(self):
        if self._engine is not None or self._engine_bad:
            return self._engine
        try:
            from rapidocr_onnxruntime import RapidOCR
            t0 = time.time()
            self._engine = RapidOCR()
            self._log("[图] OCR 引擎就绪 %.2fs" % (time.time() - t0))
        except Exception as e:                      # 没装/坏掉都不能让主流程挂
            self._engine = None
            self._engine_bad = True
            self._log("[图] OCR 不可用: %s" % e)
        return self._engine

    # ------------------------------------------------------------ 取标题带
    def band_box(self, inner_box: Tuple[int, int, int, int],
                 frame_shape: Tuple[int, ...]) -> Optional[Tuple[int, int, int, int]]:
        """内框上方的标题带 (x,y,w,h)。

        01 §1：标题栏 1~3 行在最外层边框内、深色画布上方。文档没给像素高度，
        这里取内框往上 band_h（默认 64），够放 3 行且不会吃进画布内容。
        内框贴到屏幕顶(上方不足 12px)时返回 None —— 与其乱切不如不认。
        """
        try:
            x, y, w, h = [int(v) for v in inner_box]
        except Exception:
            return None
        fh = int(frame_shape[0]) if len(frame_shape) >= 2 else 0
        fw = int(frame_shape[1]) if len(frame_shape) >= 2 else 0
        if w <= 8 or fh <= 0 or fw <= 0:
            return None
        y0 = max(0, y - self.band_h)
        if y - y0 < 12:
            return None
        x0 = max(0, x - self.band_pad)
        x1 = min(fw, x + w + self.band_pad)
        y1 = min(fh, y)
        if x1 - x0 < 12 or y1 - y0 < 10:
            return None
        return (x0, y0, x1 - x0, y1 - y0)

    def crop_title(self, frame: np.ndarray,
                   inner_box: Tuple[int, int, int, int]) -> Optional[np.ndarray]:
        box = self.band_box(inner_box, frame.shape)
        if box is None:
            return None
        x, y, w, h = box
        sub = frame[y:y + h, x:x + w]
        if sub is None or sub.size == 0:
            return None
        if sub.ndim == 2:
            sub = np.stack([sub] * 3, axis=-1)
        if sub.shape[2] == 4:
            sub = sub[:, :, :3]
        sub = sub[:, :, ::-1]                       # BGR -> RGB（RapidOCR 按 RGB 喂最稳）
        if abs(self.scale - 1.0) > 1e-3:
            import cv2
            sub = cv2.resize(sub, None, fx=self.scale, fy=self.scale,
                             interpolation=cv2.INTER_LINEAR)
        return np.ascontiguousarray(sub)

    # ------------------------------------------------------------ 匹配
    def match(self, text: str) -> Tuple[Optional[int], str, str, float]:
        """一段 OCR 文本 → (mapid, 显示名, how, 置信差)。

        how: exact / fuzzy / ambig / none
        """
        names = self.name_index()
        key = norm_name(text)
        if not key:
            return None, "", "none", 0.0
        hit = names.get(key)
        if hit:
            if len(hit) == 1:
                return hit[0], self._disp.get(hit[0], ""), "exact", 1.0
            return None, "", "ambig", 0.0          # 重名图：OCR 天生分不开，不给答案

        keys = list(names.keys())
        scored = sorted(((difflib.SequenceMatcher(None, key, k).ratio(), k) for k in keys),
                        reverse=True)[:2]
        if not scored:
            return None, "", "none", 0.0
        best_r, best_k = scored[0]
        if best_r < self.fuzzy_cutoff:
            return None, "", "none", best_r
        second = scored[1][0] if len(scored) > 1 else 0.0
        gap = best_r - second
        ids = names[best_k]
        if gap < self.gap_min or len(ids) != 1:
            # 两条候选分数咬得太近，或者这条名字本身对应多张图 —— 都不给答案
            return None, "", "ambig", gap
        return ids[0], self._disp.get(ids[0], ""), "fuzzy", gap

    def family_of(self, text: str) -> List[int]:
        """文字 -> 候选族（同主干、只差末尾编号的一批图）。

        为什么要有这一步：库里「射手训练场Ⅰ/Ⅱ/Ⅲ」是三张图，归一后是
        `射手训练场1/2/3`。OCR 把 Ⅰ 读成「！」（实测 1x~6x 全都读错，置信度 0.83），
        文字就只剩主干 `射手训练场` —— difflib 对三条候选打分完全相同，gap=0，
        按"不猜"的规矩只能判 ambig。但**主干本身是有信息量的**：它把范围从 296 张
        缩到 3 张，剩下交给小地图指纹（core/mapfinger.py 实测 0.70 vs 0.40）来分。

        判据：库名以主干开头，且主干之后只剩数字（罗马数字已被 norm_name 转成数字）。
        族太宽（>16 张）说明主干太泛，交给指纹容易瞎猜，直接放弃。
        """
        key = norm_name(text)
        if len(key) < 2:
            return []
        names = self.name_index()
        stems = [key]
        if key[-1] in _TAIL_NOISE:
            stems.append(key[:-1])          # 末尾是 OCR 噪音字符时，砍掉再试一次
        for k in stems:
            if len(k) < 2:
                continue
            hit = names.get(k)
            if hit:
                return sorted(hit)
            fam: List[int] = []
            for nk, ids in names.items():
                if nk.startswith(k) and nk[len(k):].isdigit():
                    fam.extend(ids)
            if 2 <= len(fam) <= 16:
                return sorted(set(fam))
            if len(fam) == 1 and k != key:
                return fam
        return []

    def _parse(self, raw: list) -> Optional[dict]:
        """OCR 多行结果 → 一条命中。

        三档优先级：精确 > 主干族（交给指纹选一）> 其它。
        返回里 `cands` 是候选 id 列表：单元素表示文字已经定死了，多元素表示只缩小到一族，
        由调用方决定要不要动指纹。
        """
        cands = []
        for it in (raw or []):
            try:
                txt = str(it[1])
                sc = float(it[2])
            except Exception:
                continue
            if sc < self.score_min:
                continue
            mid, name, how, conf = self.match(txt)
            if mid is not None:
                rank = 0 if how == "exact" else 1
                cands.append((rank, -sc, mid, name, how, sc, txt, [mid]))
                continue
            fam = self.family_of(txt)
            if fam:
                cands.append((2, -sc, None, "", "family", sc, txt, fam))
                continue
            if how == "ambig":
                self.stats["ambig"] += 1
        if not cands:
            return None
        cands.sort()
        _, _, mid, name, how, sc, txt, ids = cands[0]
        return {"mapid": mid, "cands": ids, "name": name, "how": how,
                "score": sc, "text": txt}

    # ------------------------------------------------------------ 投票
    def _vote(self, hit: Optional[dict]) -> None:
        if hit is None:
            self.stats["miss"] += 1
            return
        if hit.get("mapid") is None:
            return                     # 只缩到一族、指纹也没分出来：继续等下一帧
        mid = int(hit["mapid"])
        with self._lock:
            self.text = hit["text"]
            self.score = float(hit["score"])
            self.how = hit["how"]
            if self.mapid is None:
                self._votes.append(mid)
                if self._votes.count(mid) >= max(1, self.vote_first):
                    self._commit(mid, hit)
            elif mid == self.mapid:
                self._votes.clear()
                self.name = hit["name"] or self.name
            else:
                self._votes.append(mid)
                if len(self._votes) >= self.vote_need and len(set(self._votes[-self.vote_need:])) == 1:
                    self._commit(mid, hit)

    def _commit(self, mid: int, hit: dict) -> None:
        old = self.mapid
        self.mapid = int(mid)
        self.name = hit.get("name") or self._disp.get(int(mid), "")
        self._votes.clear()
        if old != self.mapid:
            self._log("[图] 识别 %s %s (%s %.2f)" %
                      (self.mapid, self.name, self.how, float(hit.get("score") or 0.0)))

    # ------------------------------------------------------------ 指纹补位 / 遮挡提示
    def _finger(self):
        """懒加载小地图指纹（第一次调用要读 296 张小地图，约 250ms；之后只走内存）。"""
        if not self.fp_enabled:
            return None
        if self._fp is None:
            try:
                from .mapfinger import MapFinger
                fk = MapFinger({"ocr": {"fp_enabled": True, "fp_min": self.fp_min,
                                        "fp_gap": self.fp_gap, "fp_occl": self.fp_occl}},
                               log=self._log)
                self._fp = fk if fk.load() else False
            except Exception as e:
                self._fp = False
                self._log("[图] 指纹不可用: %s" % e)
        return self._fp or None

    def _warn(self, key: str, msg: str) -> None:
        """遮挡/异常提示限流：同一状态 fp_warn_sec 内只打一次，状态变化立刻打。"""
        now = time.perf_counter()
        if key == self._occl_state:
            if key == "" or (now - self._occl_t) < self.fp_warn_sec:
                return
        self._occl_state = key
        self._occl_t = now
        self._log(msg)

    def fp_accept(self, score: float, gap: float) -> bool:
        """指纹采纳判据（双轨）。抽成方法是为了能单测，也免得判据散落在两处。

        实测 1366×768 射手训练场Ⅰ：分数稳定 0.511~0.517、领先 0.34（第二名只有 0.17），
        答案其实无比确定，只是绝对分没过 0.55。所以不能只看绝对分：
        「分够」**或**「分尚可但领先极大」都算过；真正模糊的（领先 < fp_gap）照样拒。
        """
        if gap < self.fp_gap:
            return False
        return score >= self.fp_min or (score >= self.fp_lo and gap >= self.fp_gap_strong)

    def _resolve_by_finger(self, frame, box, hit: Optional[dict]) -> Optional[dict]:
        """OCR 给不出唯一答案时，用小地图形状补位；顺便判断小地图有没有被挡住。

        两条独立的判断，别混：
        - `fp_occl`：**已认定**地图与当前画布的相关掉到 0.35 以下 → 认为被 UI 压住，
          只打日志、不改地图（被挡住时任何识别结果都不可信）。
        - `fp_min/fp_gap`：要不要**采纳**指纹给出的答案，分不够就继续"未识别"。
        """
        fk = self._finger()
        if fk is None:
            return hit
        try:
            x, y, w, h = [int(v) for v in box]
            roi = frame[y:y + h, x:x + w]
        except Exception:
            return hit
        if roi is None or roi.size == 0:
            return hit

        # 1) 已认定地图：先看它自己的相关有没有掉（掉 = 小地图被 UI 压住）
        if self.mapid is not None:
            sk = fk.score_of(roi, self.mapid)
            if sk is not None:
                if sk < self.fp_occl:
                    self._warn("occl", "[图] 小地图可能被遮挡：与 %d %s 相关仅 %.2f"
                                       "（正常 ≥%.2f），地图保持不变"
                               % (self.mapid, self._disp.get(self.mapid, ""), sk, self.fp_min))
                else:
                    self._warn("", "[图] 小地图恢复正常（相关 %.2f）" % sk)

        # 2) 选图：只在 OCR 缩出的候选族里选（约 5ms）。没有族就不认——
        #    全库滑窗要 98~425ms，超出 01 §5.1 单张匹配的范围，用户明确不要。
        cands = (hit or {}).get("cands")
        if not cands:
            return hit
        r = fk.best_slide(roi, cand_ids=cands)
        if r is None:
            # 画布连形状都读不出来（纯色/全黑/整体被盖住），任何图都对不上
            self._warn("occl", "[图] 小地图读不出形状（可能被 UI 遮住），地图保持不变")
            return hit
        if not self.fp_accept(r["score"], r["gap"]):
            if hit is None:
                self._warn("weak", "[图] 指纹太弱（最高 %.2f，领先 %.2f），小地图可能被遮挡"
                                   "或这张图不在库内" % (r["score"], r["gap"]))
            return hit
        out = dict(hit) if hit else {"mapid": None, "cands": [], "name": "",
                                     "how": "finger", "score": 0.0, "text": ""}
        out["mapid"] = int(r["mapid"])
        out["name"] = self._disp.get(out["mapid"], "")
        out["how"] = "finger" if not cands else "finger+族"
        out["score"] = float(r["score"])
        self.stats["finger"] += 1
        self._warn("", "")
        return out

    def force(self, mapid: int, name: str = "") -> None:
        """外部指定（--map 手工传）时用，绕过 OCR。"""
        with self._lock:
            self.mapid = int(mapid)
            self.name = name or self.display_name(mapid)
            self.how = "manual"
            self._votes.clear()

    # ------------------------------------------------------------ 异步
    def _ensure_thread(self) -> bool:
        if self._dead:
            return False
        if self._th is not None and self._th.is_alive():
            return True
        self._th = threading.Thread(target=self._worker, name="mapresolver", daemon=True)
        self._th.start()
        return True

    def submit(self, frame: np.ndarray, inner_box: Optional[Tuple[int, int, int, int]],
               now: Optional[float] = None) -> bool:
        """视觉线程调用：丢一帧进去就走，绝不等待。"""
        if not self.enabled or frame is None:
            return False
        if inner_box is None:
            # 小地图整个不见了：多半是窗口被挡住/最小化。这里必须提示 ——
            # 否则表现成"地图识别毫无反应"，因为 submit 根本没进 OCR 线程，日志一片安静。
            self._no_box += 1
            if self._no_box == 30:          # 30~40fps 下约 1 秒
                self._log("[图] 小地图没找到（连续 %d 帧），可能被窗口或 UI 遮住，地图识别暂停"
                          % self._no_box)
            return False
        if self._no_box:
            if self._no_box >= 30:
                self._log("[图] 小地图重新出现，地图识别继续")
            self._no_box = 0
        now = time.perf_counter() if now is None else now
        gap = self.interval_sec if self.mapid is not None else self.interval_cold
        if (now - self._last_submit) < gap:
            return False
        self._last_submit = now
        self.stats["submit"] += 1
        if not self._ensure_thread():
            return False
        try:
            self._q.put_nowait((frame, tuple(inner_box)))
            return True
        except queue.Full:
            try:
                self._q.get_nowait()                 # 丢掉旧的一帧，只认最新
                self._q.put_nowait((frame, tuple(inner_box)))
            except Exception:
                pass
            self.stats["drop"] += 1
            return False

    def _worker(self) -> None:
        # 线程里任何未捕获异常都会让线程静默死掉，表现成"submit 一直在涨、run 永远是 0"。
        # 必须兜住并打出来，否则这种问题只能靠猜。
        try:
            self._loop()
        except Exception as e:
            import traceback
            self._dead = True
            self._log("[图] OCR 线程异常: %s" % e)
            self._log(traceback.format_exc().replace("\n", " | ")[:400])

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                frame, box = self._q.get(timeout=0.20)
            except queue.Empty:
                continue
            eng = self._ensure_engine()
            if eng is None:
                # 引擎不可用：留着线程空转，别 return —— 上一版 return 之后每次
                # submit 都会新建一个线程，表现成 submit 涨、run 永远 0、drop 永远 0。
                time.sleep(0.5)
                continue
            sub = self.crop_title(frame, box)
            if sub is None:
                self.stats["miss"] += 1
                continue
            t0 = time.perf_counter()
            try:
                raw, _el = eng(sub)
            except Exception as e:
                self._log("[图] OCR 失败: %s" % e)
                continue
            dt = (time.perf_counter() - t0) * 1000.0
            self.stats["run"] += 1
            self._last_run = time.perf_counter()
            hit = self._parse(raw)
            # OCR 只缩到一族（或干脆没命中）时，用小地图形状补最后一步
            if hit is None or hit.get("mapid") is None:
                hit = self._resolve_by_finger(frame, box, hit)
            if hit is None or hit.get("mapid") is None:
                # 已经被判定遮挡时不刷"未命中"：那条遮挡提示才是原因，重复报只会淹日志
                if self._occl_state != "occl":
                    self._log("[图] 未命中 原文=%r (%.0fms)" %
                              (" | ".join(str(it[1]) for it in (raw or [])), dt))
            self._vote(hit)

    def close(self) -> None:
        self._stop.set()
        th = self._th
        if th is not None:
            th.join(timeout=1.0)

    # ------------------------------------------------------------ 读结果
    def result(self) -> Optional[dict]:
        with self._lock:
            if self.mapid is None:
                return None
            return {"mapid": self.mapid, "name": self.name,
                    "text": self.text, "score": self.score, "how": self.how}

    def describe(self) -> str:
        with self._lock:
            if self.mapid is None:
                return "未识别"
            return "%s %s[%s]" % (self.mapid, self.name, self.how)
