# -*- coding: utf-8 -*-
"""
UnifiedMonitor v1.2.4 —— 「国服滑鼠 = 真假图形 / CMS light」逻辑重建伪代码

说明：
1) 本文件不是原程序源码，是从 Nuitka 编译产物的符号表、常量字符串、co_varnames
   和调用到的 OpenCV/numpy 算子顺序重建出来的「等价结构描述」。
2) 函数名、类名、字段名、日志文案均为二进制里的原样字符串；
   具体数值阈值（0.5/12px/0.3s 之类）在编译期被压缩进浮点池，此处用 <...> 占位。
3) 目的：让你能按同一套结构复现"国服滑鼠"的处理链路，而不是逐字节还原。
"""

# ========================================================================
# 0. 采集
# ========================================================================
# 来源二选一：
#   window : GDI / WGC 抓游戏窗口
#   shm    : LKVM-v1 共享内存（只读打开，自动发现活跃源），低延迟，30FPS 预览
frame = capture.next_frame()              # ndarray HxWx3, BGR

# ========================================================================
# 1. SceneProbe：判定这一帧是"国服浅色档"还是"国际服深色档"
#    对应 tracker.realtime_tracker / state_machine._scan_notice
# ========================================================================
def scene_probe(frame, switches):
    bx, by, bw, bh = locate_arena(frame)          # 小游戏区域
    arena_small = resize(crop(frame, bx, by, bw, bh), (small_w, small_h))
    arena_small_hsv = cvtColor(arena_small, COLOR_BGR2HSV)

    # —— 国际服：深蓝边框 ——
    y_top_blue, y_bot_blue = band_rows(arena_small, "top"), band_rows(arena_small, "bottom")
    header_blue = in_range(arena_small_hsv[y_top_blue:y_bot_blue], BLUE_LOW, BLUE_HIGH)
    blue_ratio  = mean(header_blue)
    is_gms_blue = blue_ratio > <blue_thresh>

    # —— 国服：灰白边框 + 浅灰页眉页脚 ——
    gray_top_ratio = mean(in_range(hsv_band("top"),    GRAY_LOW, GRAY_HIGH))
    gray_bot_ratio = mean(in_range(hsv_band("bottom"), GRAY_LOW, GRAY_HIGH))
    header_gray    = mean(in_range(hsv_band("header"), GRAY_LOW, GRAY_HIGH))
    footer_gray    = mean(in_range(hsv_band("footer"), GRAY_LOW, GRAY_HIGH))
    is_cms_gray    = (gray_top_ratio > <t1> and gray_bot_ratio > <t2>
                      and header_gray  > <t3> and footer_gray  > <t4>)

    # —— 四角 patch 投票（p1..p4）——
    scores = [patch_score(p_bgr[i]) for i in range(4)]
    p_bgr  = argmax(scores)

    # —— 岩石纹理：环形采样，判断底色是不是鹅卵石/玄武岩 ——
    ring_pts  = sample_ring(arena_small, cx, cy, sr)
    ang       = angle_of(ring_pts)
    is_rock   = texture_test(ring_pts, mask_small, q1, q2, q3, q4)

    # —— 准入：必须"独立岩石校验"通过才认这一档 ——
    admission = independently_verified and is_rock
    if require_both_chrome and not (top_chrome and bottom_chrome):
        admission = False

    profile = ("CMS_LIGHT" if (is_cms_gray and admission and allow_cms_gray)
               else "GMS_DARK" if (is_gms_blue and admission and allow_gms_blue)
               else None)
    flash_ratio = flash_ratio(arena_small)     # 闪白比例（spawn 瞬间很高）
    return profile, bbox, flash_ratio, is_rock

# ========================================================================
# 2. 对话框哨兵：三块"石头缩略图"是测谎对话框的指纹
#    对应 tracker.dialog_detector
# ========================================================================
def dialog_detector_detect(frame):
    small = resize(frame, scale=<downscale>, interpolation=INTER_NEAREST)
    gray  = cvtColor(small, COLOR_BGR2GRAY)

    # 灰度卡片带：先粗筛"这是一个对话框"
    card  = in_range(gray, GRAY_CARD_BANDS)
    card  = morphologyEx(card, MORPH_CLOSE, ones(close_kernel))

    n, labels, stats, centroids = connectedComponentsWithStats(card, 8)
    thumbs, thumbs_h = [], []
    for i in range(1, n):
        bw, bh, area = stats[i, CC_STAT_WIDTH], stats[i, CC_STAT_HEIGHT], stats[i, CC_STAT_AREA]
        if <min_thumb_w> <= bw <= <max_thumb_w> and <min_thumb_h> <= bh <= <max_thumb_h>:
            thumbs.append((area, bw, bh, i)); thumbs_h.append(bh)

    thumbs.sort(key=lambda t: t[0], reverse=True)
    # 取面积最大的 3 块，且高度接近（真对话框是三块同款石头）
    top3 = thumbs[:3]
    has_three = (len(top3) == 3
                 and (max(h for _, _, h, _ in top3) - min(h for _, _, h, _ in top3)) < <h_tol>
                 and median(thumbs_h) > <min_h>)
    return DialogDetectionResult(detected=has_three, bbox=union_bbox(top3), center=center_of(top3))

# ========================================================================
# 3. 状态机：STANDBY → COUNTDOWN → ACTIVE → COOLDOWN
#    对应 tracker.state_machine / LieDetectorStateMachine
# ========================================================================
class LieDetectorStateMachine:
    cfg = TrackerConfig(max_lost_frames, min_session_frames, cooldown_duration_sec,
                        on_state_change, enable_dialog_sentinel,
                        allow_cms_light, allow_gms_dark)   # ← 国服开关

    def update(self, frame, now):
        prof, bbox, flash_ratio, is_rock = scene_probe(frame, self.switches)

        if self.state == STANDBY:
            if not (allow_cms_light or allow_gms_dark):
                return StateMachineResult(state=STANDBY, message="All shapes disabled.")

            # ① 先看对话框
            d = dialog_detector_detect(frame) if enable_dialog_sentinel else None
            if d and d.detected:
                self.dialog_roi = d.bbox
                self._set_state(COUNTDOWN)
                return res("Lie Detector dialog detected! 3s countdown...",
                           dialog_detected=True, dialog_bbox=d.bbox, dialog_center=d.center)

            # ② 再看"开局通知/白闪"（没有对话框时也要能触发，有的版本直接闪字）
            notice = self._scan_notice(frame, bbox, prof)
            if notice.has_white_candidate:
                # 瞬时脉冲不算开局（例如技能特效/系统提示闪一下）
                if notice.pulse_frames < <min_pulse_frames>:
                    return res("Trigger aborted (transient pulse of N frames).")
                self._attempt_acquisition(frame, now, notice)
                if self.acq:
                    self._set_state(ACTIVE)
                    return res("Mini-game # started! Target: " + self.acq.target_shape)

        elif self.state == COUNTDOWN:
            # 3s 内持续复核石头缩略图是否还在
            if not self._check_dialog_rock_alive(frame, self.dialog_roi):
                self._set_state(STANDBY)
                return res("Countdown canceled: CMS light disabled.")   # 开关被关时同分支
            if now - self.countdown_start >= <countdown_sec>:           # 日志: 3s
                self._set_state(ACTIVE)
                return res("Countdown expired. Standby ready.")
            return res("Lie Detector dialog countdown in progress...")

        elif self.state == ACTIVE:
            tr = self.tracker.update(frame, now)          # 见第 5 节
            if tr.target is None:
                self.lost_step += 1
                if self.lost_step > cfg.max_lost_frames:
                    self._set_state(COOLDOWN)
                    return res(f"Terminated: {prof} disabled mid-session.")
                return res("Tracking coasting (COAST)")   # 滑行态
            self.lost_step = 0
            return res("Tracking active  Pos: ({:.1f},{:.1f})".format(*tr.center),
                       track_result=tr, target_shape=tr.shape)

        elif self.state == COOLDOWN:
            if now - self.cooldown_start > cfg.cooldown_duration_sec:
                self._set_state(STANDBY)
                return res("Standby ready for next mini-game.")
            return res("Cooldown standby...")

# ========================================================================
# 4. 开局身份种子：白/绿高光 + YOLO 覆盖率自检
#    对应 _scan_notice / _check_white_candidate / _attempt_acquisition
# ========================================================================
def _check_white_candidate(self, frame):
    arena_bgr   = crop(frame, self.bbox)
    arena_small = resize(arena_bgr, (small_w, small_h))
    hsv         = cvtColor(arena_small, COLOR_BGR2HSV)

    white = in_range(hsv, WHITE_LOW, WHITE_HIGH)
    white = dilate(white, ellipse(<k))                # 粘连碎块

    # 绿色/青色高光（另一套标记色，二选一生效）
    green_raw = in_range(hsv, (green_hue_low, green_saturation_min, green_value_min),
                              (green_hue_high, 255, 255))
    green_dil = dilate(green_raw, ellipse(<k_dil>))
    cyan_dil  = dilate(in_range(hsv, CYAN_LOW, CYAN_HIGH), ellipse(<k_dil>))

    n, labels, stats, centroids = connectedComponentsWithStats(white | green_dil | cyan_dil, 8)
    c = 0; white_cnt = 0
    for i in range(1, n):
        bw, bh, area = stats[i, CC_STAT_WIDTH], stats[i, CC_STAT_HEIGHT], stats[i, CC_STAT_AREA]
        cx, cy       = centroids[i]
        if area < <min_area>: continue

        cnt = contour_of(labels == i)
        hull = convexHull(cnt)
        circ       = 4 * pi * contourArea(cnt) / (arcLength(cnt) ** 2 + eps)
        hull_circ  = 4 * pi * hull_area / (hull_perim ** 2 + eps)
        solidity   = contourArea(cnt) / (hull_area + eps)

        # 采样一圈，确认候选压在岩石背景上（排除 UI/文字/特效）
        ring_pts = sample_ring(arena_small, cx, cy, sr)
        is_rock  = classify(ring_pts) == "rock"
        if not is_rock: continue

        # 形状/尺寸过滤（真假图形的外框近乎同款）
        if not (<rel_area_min> <= area / arena_area <= <rel_area_max>): continue
        if not (<aspect_min> <= bw / bh <= <aspect_max>): continue
        if circ < <circ_min> or solidity < <solid_min>: continue

        c += 1
        # 白闪只认 spawn 窗口：white_cooldown 之后就闭嘴，防止后期被干扰
        if self.white_cooldown > 0: continue
        white_cnt += 1
        self.cands.append(dict(cx=cx, cy=cy, bw=bw, bh=bh, area=area,
                               circ=circ, hull_circ=hull_circ, solidity=solidity,
                               is_circle_geom=(circ > <circ_circle>), ring=ring_pts))

    return has_white_candidate=(white_cnt > 0), candidate(self.cands)

def _attempt_acquisition(self, frame, now, notice):
    seed = notice.candidate
    if seed is None: return

    # YOLO 同一帧的框，用来确认"模型认不认这个图形"
    boxes = yolo.detect(crop(frame, self.bbox))
    match = best_iou(seed, boxes)

    # initial_target_coverage：开局白色目标持续未被 YOLO 匹配 → 记录并放弃
    if match is None or match.score < <cov_score>:
        self.coverage.flags["model_missing_target_suspected"] = True
        # 前端文案："开局白色目标持续未被 YOLO 匹配，模型可能未覆盖该图形；已记录日志。"
        return
    self.coverage.flags["status"] = "ok"

    self.acq = StartupAcquisition(center=match.center, radius=match.r,
                                  shape=match.label)          # Circle / Square / Special
    self.tracker.seed(frame, self.acq, now)
    self.kernel = causal.init_kernel(acq.radius * <r_in_scale>)

# ========================================================================
# 5. 逐帧跟踪：不是一个算法，是四层叠加
#    对应 YoloShapeTracker + CausalShapeTracker + DecoyConstellation
# ========================================================================
def track_update(frame, now):
    # ---- 5.1 YOLO 候选（青框）----
    boxes = yolo.detect(frame)                       # 512x768 letterbox
    boxes = nms(boxes, iou=<nms_iou>, conf=<conf>)
    for b in boxes:
        b.center = weighted_centroid(frame, b)       # 掩膜面积加权，非框心
        b.solid  = solid_centroid(frame, b)

    # ---- 5.2 背景锚点补偿（镜头/窗口漂移）----
    bg_dx, bg_dy, bg_score = bg_tracker.predict_step(frame)
    if bg_score > <bg_thresh>:
        shift_all(boxes, -bg_dx, -bg_dy)             # 先扣掉全局位移再看运动
        self.last_bg_shift = (bg_dx, bg_dy)

    # ---- 5.3 因果模板跟踪（身份保持的核心）----
    prof_cur = causal.get_polar_profile(frame, pred_center, pred_radius)   # warpPolar
    deg, corr = causal.measure_rotation(prof_cur, self.ref_profile)        # FFT 相位相关
    patch     = crop(frame, pred_center, target_w, target_h)
    tmpl_score = matchTemplate(patch, self.ref_patch, TM_CCOEFF_NORMED)

    # ---- 5.4 候选打分（空间/方向/置信度多惩罚项）----
    for b in boxes:
        cost = 0
        cost += center_penalty(b, pred_center, sigma=<sigma>)        # 离预测点太远
        cost += heading_penalty(b, last_velocity, cos_min=<cos_min>)  # 方向突折
        cost += dist_penalty(b, pred_center, thresh_d=<d>)            # 超距
        cost += -score_anchor(b, anchors, anchor_scores)              # 背景锚点一致性
        if b.is_near_wall:                                            # 贴边 → 走弹墙分支
            cost += bounce_penalty(b, arena_wh)
        b.cost = cost

    # ---- 5.5 关联（匈牙利）+ 假目标星座排除 ----
    assoc = hungarian(cost_matrix(boxes, hypotheses))
    decoy.update(assoc.boxes, exclude=self.known_decoys, dt=now - self.last_t)
    cands = [b for b in assoc.boxes if not b.is_decoy]

    # ---- 5.6 运动学身份打分（小网络）----
    feats = motion_encoder.expand_kinematic_features(
                history, boxes)      # v0..v4, acc, jerk, cos, morph, ar_res, split, conf
    scores = motion_ranker.predict(feats)                    # motion-ranker-v1
    target = argmax(scores) if scores else None

    # ---- 5.7 输出平滑 + 限速（防抖，不是防检测）----
    dx, dy = target.center - last_out
    step = clamp_step(dx, dy, max_step=<max_step>)
    out  = slew_step(out, step, omega_base=<w0>, omega_fast=<w1>,
                     max_slew=<max_slew>, decay=<decay>)
    return TrackResult(center=out, shape=target.label, confidence=target.conf,
                       state="ACTIVE" if target else "COAST")

# ========================================================================
# 6. 丢帧 / 擦墙：beam 假设 + 弹墙预测 + 惯性滑行
#    对应 SpinOrbitBeamDecoder / SpinOrbitTracker
# ========================================================================
def beam_step(dt, obs):
    if obs is None:
        # 没有观测：每条假设按惯性外推，撞墙则镜像速度
        for s in beam:
            s.pos = s.pos + s.vel * dt
            if hit_wall(s.pos, arena_wh):
                s.pos, s.vel = bounce(s.pos, s.vel)       # _predict_bounce
            s.vel *= (1 - coast_vel_decay)                # 滑行衰减
            s.unseen += 1
        # 长丢帧：扩大搜索半径重捕
        if max(s.unseen for s in beam) > <reloc_after>:
            beam = global_relocalize(frame, r_expand=<r_max>)   # matchTemplate 穷举
        return output_of(beam)

    # 有观测：为新候选开"挑战者"，与现有假设配对；连续命中才夺权
    for b in obs:
        m = associate(b, beam)
        if m is None:
            beam.append(Hypothesis(track_id=next_id(), pos=b.center, vel=b.vel,
                                   score=b.conf, hits=1, unseen=0))
        else:
            m.pos, m.vel = smooth(m, b); m.hits += 1; m.unseen = 0
            m.score = fg_ratio(m, b) * (1 + <hits_w>) - <unseen_w> * m.unseen
    beam = prune(beam, keep=<beam_k>)                       # 保留 top-k
    return output_of(beam)

# ========================================================================
# 7. 输出：安全门 → 拟人滤波 → 弹道 → 节流 → 出口
# ========================================================================
def act(track_result):
    # ---- 7.1 安全门（任何一条不满足就不动）----
    if not mouse_control_enabled:            return            # 只出建议
    if target_not_foreground:                return            # 游戏窗口不在前台
    if delivery_error or delivery_uncertain: return
    if blocked or interrupted or user_interrupted: return       # F7 中断

    # ---- 7.2 拟人滤波：卡尔曼（human_mouse 开关控制）----
    cursor = get_cursor()                                       # 真实指针位置
    filt   = HumanPursuitFilter(res_scale=<res>)
    filt.seed(cursor, track_result.center)
    for _ in range(<sub_steps>):
        filt.update_observation(track_result.center, dt)
        filt.update_target_velocity()
        p = filt.step()                                         # 平滑后的目标点

    # ---- 7.3 弹道规划：多阶贝塞尔 + 非线性变速 ----
    if human_mouse:
        plan = HumanBallisticPlanner().plan_and_execute(
                   start=cursor, end=p, phases=<n>,
                   ease_in=<a>, ease_out=<b>, jitter=<j>)        # 起步加速/末段减速
    else:
        plan = [p]

    # ---- 7.4 节流线程：固定节拍下发，不阻塞检测 ----
    pacer.submit(plan, on_interrupt=is_interrupted)

    # ---- 7.5 出口（三选一，由 control_mode 决定）----
    if control_mode == "local":
        GuardedMouse.move(p); GuardedMouse.click(slot)          # SendInput / set_last_pos
    elif control_mode == "script_bridge":
        tcp_send({"host": "127.0.0.1", "port": 24910,
                  "frames": plan, "click": slot})               # 明文 NDJSON
    else:  # external / UGP1
        ExternalIpcMouseSink._run_ballistic(plan, slot, round_id)   # 加密管道，滤波后坐标
