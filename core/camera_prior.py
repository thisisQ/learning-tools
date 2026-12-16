# -*- coding: utf-8 -*-
"""稀疏背景光流 + 镜头先验屏幕坐标推演（移植自 player_localization_standalone）。

核心原则（与原版保持一致）：
1. 稀疏背景光流只做帧间镜头位移估计，不作为身份确认。
2. 只有真实视觉匹配（名牌 / YOLO）才能刷新 `visual_at` 锚点；
   纯估算输出永远不会刷新视觉锚点，防止误差无限漂移。
3. 支持两级工作：
   - 有有效世界坐标 `world_pos` 时：结合 `world - camera` 与背景光流做随机游走卡尔曼估计；
   - 暂缺世界坐标时：在短时窗内仅用背景光流对最近视觉脚底坐标做补偿。
"""
from __future__ import annotations

import math
from collections import deque
from typing import Iterable, Optional, Sequence, Tuple

import cv2
import numpy as np


def _normalize_regions(regions: Optional[Iterable]) -> Tuple[Tuple[int, int, int, int], ...]:
    out = []
    if not regions:
        return ()
    for r in regions:
        if isinstance(r, dict):
            x, y, w, h = r.get("x", 0), r.get("y", 0), r.get("w", 0), r.get("h", 0)
        elif isinstance(r, (tuple, list)) and len(r) >= 4:
            x, y, w, h = r[0], r[1], r[2], r[3]
        else:
            continue
        x, y, w, h = int(x), int(y), int(w), int(h)
        if w > 0 and h > 0:
            out.append((x, y, w, h))
    return tuple(out)


class BackgroundFlowEstimator:
    """下采样稀疏 LK 光流，剔除人物自身与 UI 排除区，输出背景帧间位移。"""

    def __init__(self, scale: float = 0.5, max_corners: int = 90) -> None:
        self.scale = float(scale)
        self.max_corners = int(max_corners)
        self._prev_small: Optional[np.ndarray] = None
        self._prev_pts: Optional[np.ndarray] = None
        self._prev_ts: Optional[float] = None
        self._shape: Optional[Tuple[int, int]] = None
        self.epoch: int = 0
        self.offset: Tuple[float, float] = (0.0, 0.0)
        self.quality: float = 0.0
        self.valid: bool = False
        self.last_ts: Optional[float] = None

    def reset(self) -> None:
        self._prev_small = None
        self._prev_pts = None
        self._prev_ts = None
        self._shape = None
        self.epoch += 1
        self.offset = (0.0, 0.0)
        self.quality = 0.0
        self.valid = False
        self.last_ts = None

    def _build_mask(self, small_shape: Tuple[int, int],
                    player_box: Optional[Tuple[int, int, int, int]],
                    exclusions: Tuple[Tuple[int, int, int, int], ...]) -> np.ndarray:
        sh, sw = small_shape
        mask = np.full((sh, sw), 255, dtype=np.uint8)
        s = self.scale
        # 屏蔽顶部/底部常见 UI 边缘（状态栏、聊天区、小地图边角）
        top_cut = max(0, min(sh, int(round(sh * 0.04))))
        bot_cut = max(0, min(sh, int(round(sh * 0.88))))
        if top_cut > 0:
            mask[:top_cut, :] = 0
        if bot_cut < sh:
            mask[bot_cut:, :] = 0
        for rx, ry, rw, rh in exclusions:
            x0 = max(0, int(math.floor(rx * s)))
            y0 = max(0, int(math.floor(ry * s)))
            x1 = min(sw, int(math.ceil((rx + rw) * s)))
            y1 = min(sh, int(math.ceil((ry + rh) * s)))
            if x1 > x0 and y1 > y0:
                mask[y0:y1, x0:x1] = 0
        if player_box is not None:
            px, py, pw, ph = player_box
            pad = 24
            x0 = max(0, int(math.floor((px - pad) * s)))
            y0 = max(0, int(math.floor((py - pad) * s)))
            x1 = min(sw, int(math.ceil((px + pw + pad) * s)))
            y1 = min(sh, int(math.ceil((py + ph + pad) * s)))
            if x1 > x0 and y1 > y0:
                mask[y0:y1, x0:x1] = 0
        return mask

    def update(self, gray: np.ndarray, now: float,
               player_box: Optional[Tuple[int, int, int, int]] = None,
               exclusions: Tuple[Tuple[int, int, int, int], ...] = (),
               prescaled: bool = False,
               full_shape: Optional[Tuple[int, ...]] = None) -> Tuple[bool, Tuple[float, float], float]:
        if gray is None or gray.size == 0:
            self.valid = False
            return False, (0.0, 0.0), 0.0
        s = self.scale
        if prescaled:
            # 调用方已按 s 缩到工作分辨率并转灰度：省掉整帧 float32 转换与二次缩放。
            # 尺寸口径仍按整帧记，shape 变化判断与位移单位保持一致。
            if full_shape is not None and len(full_shape) >= 2:
                fh, fw = int(full_shape[0]), int(full_shape[1])
            else:
                fh = int(round(gray.shape[0] / s))
                fw = int(round(gray.shape[1] / s))
            small = gray
            sh, sw = small.shape[:2]
        else:
            fh, fw = gray.shape[:2]
            sw, sh = max(32, int(round(fw * s))), max(32, int(round(fh * s)))
            small = cv2.resize(gray, (sw, sh), interpolation=cv2.INTER_AREA)
        if self._shape != (fh, fw) or (self._prev_ts is not None and (now - self._prev_ts) > 0.5):
            self.reset()
            self._shape = (fh, fw)
        if small.dtype != np.uint8:
            small = np.clip(small, 0, 255).astype(np.uint8)

        mask = self._build_mask((sh, sw), player_box, exclusions)
        delta_full = (0.0, 0.0)
        valid = False
        quality = 0.0
        tracked_pts: Optional[np.ndarray] = None

        if self._prev_small is not None and self._prev_pts is not None and len(self._prev_pts) >= 8:
            nxt, st, err = cv2.calcOpticalFlowPyrLK(
                self._prev_small, small, self._prev_pts, None,
                winSize=(15, 15), maxLevel=2,
                criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 15, 0.03),
            )
            if nxt is not None and st is not None:
                ok = st.reshape(-1) == 1
                if np.count_nonzero(ok) >= 6:
                    p0 = self._prev_pts.reshape(-1, 2)[ok]
                    p1 = nxt.reshape(-1, 2)[ok]
                    # 屏蔽落入人物框/排除区的新点
                    keep = []
                    for i, (x1, y1) in enumerate(p1):
                        ix, iy = int(round(x1)), int(round(y1))
                        if 0 <= ix < sw and 0 <= iy < sh and mask[iy, ix] > 0:
                            keep.append(i)
                    if len(keep) >= 6:
                        diffs = (p1[keep] - p0[keep]) / s
                        med = np.median(diffs, axis=0)
                        resid = np.linalg.norm(diffs - med, axis=1)
                        inliers = resid <= 4.0
                        inlier_n = int(np.count_nonzero(inliers))
                        if inlier_n >= 5:
                            robust = np.median(diffs[inliers], axis=0)
                            dx, dy = float(robust[0]), float(robust[1])
                            max_step_x = max(80.0, fw * 0.15)
                            max_step_y = max(80.0, fh * 0.15)
                            if math.isfinite(dx) and math.isfinite(dy) and abs(dx) <= max_step_x and abs(dy) <= max_step_y:
                                delta_full = (dx, dy)
                                self.offset = (self.offset[0] + dx, self.offset[1] + dy)
                                quality = min(1.0, inlier_n / 20.0)
                                valid = True
                                # 只保留存活内点，下一帧直接在这批点上继续 LK，不再整帧重提角点。
                                tracked_pts = p1[keep][inliers].reshape(-1, 1, 2).astype(np.float32)

        # 仅在点数不足（< 一半）或本轮跟踪无效时重提角点；否则沿用存活内点。
        need_reseed = (tracked_pts is None or len(tracked_pts) < self.max_corners // 2)
        if need_reseed:
            self._prev_pts = cv2.goodFeaturesToTrack(
                small, maxCorners=self.max_corners, qualityLevel=0.04,
                minDistance=max(8, int(round(16 * s))), mask=mask, blockSize=5,
            )
        else:
            self._prev_pts = tracked_pts

        self._prev_small = small
        self._prev_ts = now
        self.valid = valid
        self.quality = quality
        self.last_ts = now if valid else self.last_ts
        return valid, delta_full, quality


class ScreenCameraPrior:
    """结合世界坐标与稀疏背景光流的屏幕脚底先验估计器。"""

    def __init__(self, max_anchor_age: float = 3.0) -> None:
        self.max_anchor_age = float(max_anchor_age)
        self.flow_est = BackgroundFlowEstimator()
        self.reset()

    def reset(self) -> None:
        self.key: Optional[Tuple] = None
        self.camera: Optional[list] = None
        self.variance: Optional[list] = None
        self.follow: Optional[list] = None
        self.at: Optional[float] = None
        self.visual_at: Optional[float] = None
        self.last_visual_feet: Optional[Tuple[float, float]] = None
        self.flow_only_feet: Optional[Tuple[float, float]] = None
        self.flow_only_at: Optional[float] = None
        self.raw_reference: Optional[list] = None
        self.raw_changed_at: Optional[list] = None
        self.raw_history: deque = deque(maxlen=120)
        self.last_packet: Optional[dict] = None
        self.flow_est.reset()

    def observe_frame(self, gray: np.ndarray, now: float,
                      player_box: Optional[Tuple[int, int, int, int]] = None,
                      exclusion_regions: Optional[Iterable] = None,
                      prescaled: bool = False,
                      full_shape: Optional[Tuple[int, ...]] = None) -> Tuple[bool, Tuple[float, float], float]:
        exclusions = _normalize_regions(exclusion_regions)
        valid, delta, quality = self.flow_est.update(
            gray, now, player_box=player_box, exclusions=exclusions,
            prescaled=prescaled, full_shape=full_shape,
        )
        if valid and self.flow_only_feet is not None:
            # 背景相对屏幕位移 (dx, dy) -> 若世界静止，人在屏幕上随镜头反向移动?
            # 实际上：屏幕固定物体移动 delta = (dx, dy)，说明镜头移动 -delta，
            # 人在世界不动时，屏幕坐标也跟着背景一起移动 delta！
            self.flow_only_feet = (self.flow_only_feet[0] + delta[0],
                                   self.flow_only_feet[1] + delta[1])
            self.flow_only_at = now
        return valid, delta, quality

    def confirm_visual(self, screen_feet: Tuple[float, float], now: float,
                       shape: Tuple[int, ...],
                       world_pos: Optional[Tuple[float, float]] = None,
                       steps: Tuple[float, float] = (16.0, 16.0)) -> None:
        """只有真实视觉命中（名牌 / YOLO）时调用，绝不在纯估算分支调用。"""
        sx, sy = float(screen_feet[0]), float(screen_feet[1])
        if not (math.isfinite(sx) and math.isfinite(sy)):
            return
        self.visual_at = now
        self.last_visual_feet = (sx, sy)
        self.flow_only_feet = (sx, sy)
        self.flow_only_at = now
        if world_pos is not None and len(world_pos) >= 2:
            wx, wy = float(world_pos[0]), float(world_pos[1])
            if math.isfinite(wx) and math.isfinite(wy):
                self.camera = [wx - sx, wy - sy]
                self.variance = [max(4.0, (steps[0] ** 2) / 12.0),
                                 max(4.0, (steps[1] ** 2) / 12.0)]
                self.at = now

    def predict(self, now: float, shape: Tuple[int, ...],
                world_pos: Optional[Tuple[float, float]] = None,
                steps: Tuple[float, float] = (16.0, 16.0),
                flow_delta: Tuple[float, float] = (0.0, 0.0),
                flow_valid: bool = False,
                flow_quality: float = 0.0,
                map_id: Optional[int] = None,
                horizontal_moving: bool = False) -> Optional[dict]:
        """推演当前帧屏幕上的预计脚底位置与搜索 ROI。"""
        fh, fw = int(shape[0]), int(shape[1])
        age = (now - self.visual_at) if self.visual_at is not None else None
        anchored = age is not None and 0.0 <= age <= self.max_anchor_age

        # 情况 A：有新鲜世界坐标（来自 WorldCoord）
        if world_pos is not None and len(world_pos) >= 2 and all(math.isfinite(float(v)) for v in world_pos):
            wx, wy = float(world_pos[0]), float(world_pos[1])
            key = (map_id, fw, fh)
            if self.key is not None and key != self.key:
                # 切图或分辨率变化：清空旧镜头锚点
                self.camera = None
                self.variance = None
                self.visual_at = None
                self.raw_reference = None
                self.raw_history.clear()
                anchored = False
                age = None
            self.key = key

            sx_step = max(1.0, abs(float(steps[0])))
            sy_step = max(1.0, abs(float(steps[1])))
            if self.raw_reference is None:
                self.raw_reference = [wx, wy]
                self.raw_changed_at = [now, now]
            for i, val in enumerate((wx, wy)):
                st = sx_step if i == 0 else sy_step
                if abs(val - self.raw_reference[i]) > max(1.0, st * 1.75):
                    self.raw_reference[i] = val
                    self.raw_changed_at[i] = now
            stationary = [now - self.raw_changed_at[i] >= 0.25 for i in (0, 1)]
            if horizontal_moving:
                stationary[0] = False

            if not self.raw_history or now > self.raw_history[-1][0]:
                self.raw_history.append((now, (wx, wy)))
            while len(self.raw_history) > 2 and now - self.raw_history[1][0] > 0.8:
                self.raw_history.popleft()
            if len(self.raw_history) >= 3:
                hist = list(self.raw_history)
                for i in (0, 1):
                    st = sx_step if i == 0 else sy_step
                    changes = [b[1][i] - a[1][i] for a, b in zip(hist, hist[1:])]
                    net, travel = sum(changes), sum(abs(v) for v in changes)
                    if (abs(net) >= max(1.0, st * 0.5) and travel > 0
                            and abs(net) / travel >= 0.85
                            and sum(abs(v) > 1e-6 for v in changes) >= 2):
                        stationary[i] = False

            if self.follow is None:
                self.follow = [fw * 0.5, fh * 0.55]
            dt = max(0.0, min(0.25, now - self.at)) if self.at is not None else 0.0
            target = [wx - self.follow[0], wy - self.follow[1]]
            if self.camera is None:
                self.camera = list(target)
                self.variance = [(fw * 0.22) ** 2, (fh * 0.25) ** 2]
            elif dt > 0.0:
                q = max(0.1, min(1.0, float(flow_quality))) if flow_valid else 0.25
                if flow_valid:
                    for i in (0, 1):
                        if not stationary[i]:
                            self.camera[i] -= float(flow_delta[i])
                    self.variance = [
                        v + (100.0 if stationary[i] else 400.0 / q) * dt
                        for i, v in enumerate(self.variance)
                    ]
                else:
                    alpha = 1.0 - math.exp(-dt / 0.25)
                    self.camera = [
                        self.camera[i] + (0.0 if stationary[i] else alpha) * (target[i] - self.camera[i])
                        for i in (0, 1)
                    ]
                    self.variance = [
                        v + (100.0 * dt if stationary[i] else (180.0 * dt) ** 2)
                        for i, v in enumerate(self.variance)
                    ]
            self.at = now
            screen = (wx - self.camera[0], wy - self.camera[1])
            sigma = (math.sqrt(self.variance[0] + sx_step ** 2 / 12.0),
                     math.sqrt(self.variance[1] + sy_step ** 2 / 12.0))
            usable = bool(
                anchored
                and sigma[0] <= fw * 0.15
                and sigma[1] <= fh * 0.18
                and 0.0 <= screen[0] < fw
                and 0.0 <= screen[1] < fh
            )
            pkt = {
                "screen": screen,
                "sigma": sigma,
                "anchored": bool(anchored),
                "usable": usable,
                "anchor_age": age,
                "source": "world_flow" if flow_valid else "world_follow",
            }
            self.last_packet = pkt
            return pkt

        # 情况 B：尚无有效世界坐标，但有短时内的真实视觉锚点 + 光流位移
        if anchored and age <= 0.8 and self.flow_only_feet is not None:
            sx, sy = self.flow_only_feet
            if 0.0 <= sx < fw and 0.0 <= sy < fh:
                sig = 18.0 + age * 60.0
                pkt = {
                    "screen": (float(sx), float(sy)),
                    "sigma": (sig, sig),
                    "anchored": True,
                    "usable": bool(sig <= fw * 0.12),
                    "anchor_age": age,
                    "source": "flow_only",
                }
                self.last_packet = pkt
                return pkt

        self.last_packet = None
        return None
