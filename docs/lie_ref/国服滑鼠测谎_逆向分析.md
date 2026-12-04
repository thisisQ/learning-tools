# 国服滑鼠（真假图形）测谎模块逆向分析

对象：`UnifiedMonitor v1.2.4`（`bin/UnifiedMonitorCore.exe`，21.1 MB）
范围：只分析 **国服滑鼠 = 真假图形小游戏（shapes / CMS light 档）** 的实现逻辑，不含蘑菇换位、数字测谎、卡密与模型加密。

---

## 0. 结论先说

这套“国服滑鼠”不是“截屏 → YOLO → 点最像的那个”这么简单，而是一条**五级流水线**：

**开场触发（对话框识别）→ 开局身份种子（白/绿高光候选 + YOLO 覆盖率校验）→ 逐帧多假设跟踪（模板/极坐标相位相关 + 背景锚点补偿 + 假目标星座排除 + 运动特征打分）→ 抗丢帧/擦墙预测（beam 搜索 + 弹墙预测 + 惯性滑行）→ 拟人化控鼠输出（卡尔曼滤波 + 多阶贝塞尔弹道 + 节流 pacer + 安全门控）**

也就是说，**YOLO 只负责“候选框”，真正的“哪一个是真图形”是靠时序模型（运动学特征 + 模板相位）判定的**。这与界面上“青色框=全部候选 / 黄绿框=锁定真目标 / 红准星=输出位置”完全对应。

---

## 1. 证据来源与可信度

这个包**不是 PyInstaller**：文件里没有 `MEI` 归档魔法、没有 `PYZ-00.pyz`、没有 3.12 pyc 头，`bin/` 下是 `python312.dll + .pyd` 布局，属于 **Nuitka 编译型打包**（`NUITKA_PACKAGE_tracker` 字符串可直接看到）。因此**拿不到源码，也反编译不出字节码**。

本次结论全部来自三类静态证据，可信度标注如下：

| 证据类型 | 例子 | 可信度 |
|---|---|---|
| 模块/类/方法限定名（`__qualname__` 常量） | `tracker.state_machine`、`uCausalShapeTracker._measure_rotation` | 高（原样字符串） |
| 常量字符串、日志文案、源码内变量名（co_names/co_varnames） | `uLie Detector dialog detected! 3s countdown...`、`aprecomputed_arena_small_hsv` | 高（顺序即代码顺序） |
| 调用到的库函数与管线先后 | `cv2.warpPolar` → `np.fft.fft` → `matchTemplate(TM_CCOEFF_NORMED)` | 高 |
| 具体数值阈值（`0.6 / 12px / 200ms` 之类） | 只能看到双精度常量的原始字节 | **低，本文不编造** |

> 模型本身是 `MXDM-v1-AES-256-GCM` 加密并与卡密+机器码绑定，本文不涉及解密、不涉及授权绕过；也建议不要在这上面花时间。

---

## 2. 模块与类职责表（逆向还原的源码结构）

```
tracker/
├─ state_machine.py        LieDetectorStateMachine, TrackerConfig, TrackResult, DetectorState
├─ dialog_detector.py      DialogDetector, DialogDetectionResult      # 测谎对话框(三石头缩略图)
├─ baseline_tracker.py     CausalShapeTracker                          # v2.7 opencv 基线
├─ realtime_tracker.py     CausalShapeTracker(YoloShapeTracker 基类)
├─ yolo_tracker.py         YoloShapeTracker, YoloTrackingController    # YOLO 候选 + 关联
├─ yolo_motion_tracker.py  YoloMotionTracker                           # 运动主跟踪
├─ startup_acquisition.py  StartupAcquisition                          # 开局身份获取
├─ startup_layout.py       StartupLayout                               # 开局布局/区域
├─ spin_orbit_tracker.py   SpinOrbitTracker                            # spin-orbit-v2.5
├─ spin_analyzer.py        PolarSpinDetector                           # 极坐标环旋转检测
├─ orbit_constellation.py  DecoyConstellation                          # 假目标“星座”建模
├─ motion_decoder.py       MotionDecoder / MotionEncoder               # 运动特征编解码
├─ motion_features.py      expand_kinematic_features                   # v/acc/jerk/cos/morph...
├─ motion_ranker.py        MotionRanker                                # 小网络身份打分
├─ phase_registration.py   相位配准（旋转/背景对齐）
├─ reticle_preprocess.py   准星/高光预处理（白、绿、青掩膜）
├─ ellipse_motion.py       EllipseMotion                               # 椭圆轨道拟合
├─ initial_target_coverage.py  开局白色目标覆盖率校验
├─ background_identity.py  BackgroundOrbitTracker                      # 背景漂移校正
└─ dml_adapter.py          DirectML/CUDA 后端选择
```

关键类清单（均为二进制内原样字符串）：

- `LieDetectorStateMachine`：`set_switches / current_profile / _set_state / _check_dialog_rock_alive / _check_white_candidate / _scan_notice / _attempt_acquisition / update / _update_impl / reset`
- `CausalShapeTracker`：`update / _detect_dialog_arena / _init_kernel / _get_history_frame / _get_polar_profile / _measure_rotation / _global_relocalize / reset`
- `DecoyConstellation`：`update`（匈牙利匹配 + 星座一致性）
- `MotionEncoder / MotionRanker`：`encode / expand_kinematic_features / predict / load`
- `SpinOrbitTracker`：`seed / update / coast / get_motion_support / set_registration / on_flash / _weighted_centroid / _solid_centroid / _slew_step / _build_diagnostics`
- `SpinOrbitBeamDecoder`：`seed / step / coast / output / _predict_bounce / _confirmed_recovery / update_scale`
- `StabilizedTrack / MotionDecoder / EllipseMotion`：`observe / predict_stab / coast`、`step / coast / output`
- `HumanPursuitFilter`：`_kf_seed / _kf_clean / _reset_kf_state / _res_scale / _get_cursor / tick_motion / update_observation / _update_target_velocity / step`
- `HumanBallisticPlanner`：`plan_and_execute / _is_interrupted`
- `AsyncPursuitPacer`：`submit / _run / set_last_pos / consume_interrupted / disarm / close`
- `GuardedMouse`：`move / click / _pacer_safety_check / reset_pursuit`

---

## 3. 整体数据流

```
                ┌──────────── 采集层 ────────────┐
                │ 窗口 GDI/WGC  或  LKVM-v1 共享内存 │  30 FPS 预览
                └──────────────┬────────────────┘
                               ▼
                ① SceneProbe.scan_ 场景判定（国服/国际服）
                    灰度带比 / 蓝色带比 / 四角 patch / 岩石纹理
                               ▼
                ② 测谎对话框识别（DialogDetector）
                    downscale → MORPH_CLOSE → connectedComponents
                    → 取面积最大的 3 个“石头缩略图” → 3s 倒计时
                               ▼
                ③ 开局身份获取（_scan_notice → _check_white_candidate → _attempt_acquisition）
                   白/绿高光连通域（area/aspect/circularity/solidity/ring 落在岩石上）
                   + YOLO 覆盖率校验（initial_target_coverage）
                               ▼
                ④ 逐帧跟踪（CausalShapeTracker + YoloShapeTracker）
                   YOLO 候选 → 关联/匈牙利 → 极坐标模板(FFT 相位相关) → 旋转测量
                   → 背景锚点补偿 → 假目标星座排除 → 运动特征打分
                               ▼
                ⑤ 输出（TrackResult.center）→ UnifiedControls.act
                   安全门控 → HumanPursuitFilter(KF) → HumanBallisticPlanner
                   → AsyncPursuitPacer → GuardedMouse / ExternalIpcMouseSink
```

---

## 4. 状态机（这是“会不会动手”的总开关）

`DetectorState` 只有四个状态，日志文案即状态机注释：

| 状态 | 进入条件 | 状态内动作 | 退出 |
|---|---|---|---|
| `STANDBY` | 初始 / 冷却结束 | 每帧跑 `_scan_notice` 找“开局通知”与对话框；“Standby ready for next mini-game.” | 检测到对话框或通知 |
| `COUNTDOWN` | 对话框命中（`_has_three_rock_thumbnails`） | 固定 3 s 倒计时：“Lie Detector dialog detected! 3s countdown...”；倒计时中持续校验 `_check_dialog_rock_alive`（对话框是否还在） | 到点 → `ACTIVE`；对话框消失 → 回 `STANDBY`（“Countdown canceled: CMS light disabled.” 只是开关被关时的分支） |
| `ACTIVE` | 倒计时结束 | “Waiting for mini-game spawn...”→ 拿到首帧 → “Mini-game #N started! Target: {shape}”；逐帧 `update()`；`COAST` 是此状态内的**跟踪模式**而非独立状态 | 结束判定 → `COOLDOWN` |
| `COOLDOWN` | 局结束 / 目标消失 | “Cooldown standby...”，等 `cooldown_duration_sec` | 回 `STANDBY` |

`TrackerConfig` 里能读到的字段（值被编译成常量，读不出具体数字）：

```python
max_lost_frames        # 连续丢帧上限（超出即判结束）
min_session_frames     # 有效局最短帧数（防止误触发）
cooldown_duration_sec  # 局间冷却
on_state_change        # 状态回调（写日志/推送前端）
enable_dialog_sentinel # 对话框哨兵开关
allow_cms_light        # ← 国服滑鼠开关
allow_gms_dark         # ← 国际服滑鼠开关
```

另有两条防御性逻辑，能在字符串里直接读到：

- `Trigger aborted (transient pulse of N frames).` —— 开局触发信号（白闪/通知）只持续 N 帧就消失时，判定为“瞬时脉冲”而非真开局，直接放弃触发。
- `Terminated: {profile} disabled mid-session.` / `All shapes disabled.` —— 中途关开关会立刻终止本局并丢弃身份。

---

## 5. 国服（CMS light）专用的场景判定

国服版本是**浅色鹅卵石/水波纹背景 + 灰白边框**，国际服是**深色玄武岩背景 + 深蓝边框**，所以第一件事是“这帧到底属于哪一档”，否则用错模型和阈值。

`_scan_notice` / `SceneProbe.scan` 里出现的量（按代码顺序）：

```
bx by bw bh fh fw              # 竞技场/小游戏区域
arena_bgr arena_small arena_small_hsv
flash_ratio                    # 闪白比例
is_detected_gms
x_left x_right
y_top_blue y_bot_blue header_blue hsv_blue blue_ratio   → is_gms_blue
gray_top_ratio y_top_gray y_bot_gray header_gray hsv_gray
  h_g s_g v_g
gray_bot_ratio y_top_bot y_bot_bot footer_gray hsv_footer
dark_small
p_w p_h p1_bgr p2_bgr p3_bgr p4_bgr scores p_bgr        # 四角 patch 打分
is_rock                        # 岩石/鹅卵石纹理判定
mask_small q1 q2 q3 q4
```

也就是说国服判定是**三重证据**：

1. **顶部/底部/页眉/页脚的灰度占比**（`gray_top_ratio`、`gray_bot_ratio`、`header_gray`、`footer_gray`）；
2. **四角 patch 的颜色一致性**（`p1~p4_bgr` 打分，`scores` 排序）——国服四角是浅灰岩石，国际服是深蓝；
3. **岩石纹理检查**（`is_rock` / `is_rock_arena`，用环形采样 `ring_pts`、`ang`、掩膜后的纹理统计）。

另有两个开关级字段：

- `require_both_chrome`：要求“上下边框”都成立才认这一档（防误判）；
- `independent_rock_check` / `independently_verified` / `admission` / `allow_cms_gray`：**准入判定**——只有在独立岩石校验通过的前提下，才允许用“灰度档”接纳这一局（避免把别的浅色界面当成测谎场地）。

`_check_dialog_rock_alive` 会每隔一小段时间复核对话框 ROI 里的三块石头缩略图是否还在，防止“倒计时期间玩家跑掉/对话框被点掉”还继续开枪。

---

## 6. 开局身份种子（最关键的一步）

真假图形小游戏里，所有图形长得几乎一样（灰白边框），真正的那个只在开局有一个**高光标记**。所以流程是“先用高光拿到身份，再用跟踪保持身份”：

```python
# _scan_notice 里已出现的中间量
small_crop, small_white, num, stats, centroids   # 白色高光连通域
small_hsv, bw, bh, cx, cy, sr, ring_pts, ang     # 候选形状的外接尺寸 + 环形采样
px, py, ring, is_rock                            # 环上像素是否落在岩石背景

# _check_white_candidate 判定维度（全部来自 co_varnames）
area / rel_area / aspect(rel_dim) / circularity(circ)
hull_circ / solidity
is_circle_geom / ring 采样命中率
white_threshold / white_cnt / dup_thresh
```

判定顺序（按字符串在代码中的先后）：

1. 取白（`inRange` HSV 高亮）→ 连通域 `connectedComponentsWithStats`；
2. 用 `area / rel_area / rel_dim / circularity / solidity` 过滤掉文字、UI、特效碎片；
3. 用环形采样确认这个候选**压在岩石背景上**（`is_rock`），排除 UI 白块；
4. 白闪只在 spawn 瞬间有效，`white_cooldown` 之后不再接受新白候选（防止后期干扰）；
5. `_attempt_acquisition` 把它作为**身份种子**交给 `CausalShapeTracker`，并记入 `initial_target_coverage`；
6. `initial_target_coverage` 与 YOLO 框对齐：若“开局白色目标持续未被 YOLO 匹配”，前端会提示 **“模型可能未覆盖该图形；已记录日志。”**（这是原文文案，说明它确实在做覆盖率自检）。

颜色不止白色：反汇编里还有一整套**绿色/青色高光**参数：

```
green_hue_low / green_hue_high / green_saturation_min / green_value_min
green_raw → green_dil(dilate) → green_comp
cyan_mask / cyan_dil / prev_comp
inter_diff            # 帧间差，用于判断“还在闪/已溶解”
is_dissolving
```

所以实现里同时支持“白闪”和“绿/青高亮”两种开场标记，用 `inter_diff` + `is_dissolving` 判断标记是否已经消失（消失即进入纯跟踪阶段）。

---

## 7. 逐帧跟踪：真假判定到底怎么做的

### 7.1 候选与关联

- YOLO（`shapes_yolo11s_dual_bg_v3`，输入 512×768，双背景训练，11n 版标称 mAP50=0.9936）给出所有候选框（界面上的青框）；
- `YoloShapeTracker._associate` 做框关联（内部用匈牙利匹配：`scipy` 的 `linear_sum_assignment` 符号在 `background_identity.py` 与 `orbit_constellation.py` 中可见）；
- `_weighted_centroid` / `_solid_centroid` 用掩膜面积加权求中心，而不是简单取框中心（斜边/贴边时更稳）；
- `_chrome_bands` / `_clamp` / `_coast` / `_smooth`：边框带校验、坐标钳制、丢帧滑行、输出平滑。

### 7.2 因果模板跟踪（`CausalShapeTracker`）

这是“身份不丢”的核心，全部用 OpenCV 经典算子，不依赖深度模型：

```python
# _detect_dialog_arena
frame_norm → COLOR_BGR2GRAY → findContours(RETR_EXTERNAL)
→ contourArea / arcLength / convexHull → solidity + circularity 打分 → 竞技场框

# _init_kernel
按 target_radius、r_in_scale 生成环形核（getStructuringElement(MORPH_ELLIPSE) + dilate）
建立参考 patch（ref_d）与参考重心（target_gx/target_gy）

# _get_polar_profile
crop(pad) → cv2.warpPolar(WARP_POLAR_LINEAR) → annular 平均 → 归一化 profile
（把“形状的边缘”变成 1D 角向信号，旋转就变成平移）

# _measure_rotation
np.fft.fft(profile_cur) * np.conj(np.fft.fft(profile_ref)) → ifft → argmax
→ deg（相位相关估旋转角），再配 TM_CCOEFF_NORMED 的 matchTemplate 做兜底几何匹配

# _global_relocalize
search_r 范围内做候选穷举 + matchTemplate，丢目标后重新定位
```

这段解释了为什么必须用“极坐标 + FFT”：真假图形在小游戏里会**旋转/轻微形变**，框中心会漂；用角向 profile 的相位相关可以在 1~2 px 抖动下仍算出旋转量，从而保持同一身份，而不是每帧重新猜。

### 7.3 背景锚点补偿

`ax / ay / anchors / shifts / anchor_scores / p_bg / res_bg / bg_dx / bg_dy / last_bg_shift`（`_detect_dialog_arena`、`BackgroundOrbitTracker.apply_offset_correction`）：

- 用小范围模板在背景（岩石纹理）里找位移，得到 `bg_dx/bg_dy`；
- 把候选坐标减去这个全局位移，消除“镜头飘/窗口抖动/背景滚动”造成的假运动；
- `anchor_scores` 低于阈值就不补偿（避免补偿本身被假目标带偏）。

### 7.4 假目标星座（`DecoyConstellation`）

界面上的“假目标”是成组出现的。实现里把它当成**星座**来建模：

```python
update(boxes, exclude, dt):
    centers / sizes / orbital(预测位置) / old / good
    distances(nearest) → scores → costs → Hungarian(linear_sum_assignment)
    offsets / instantaneous / anchor_positions / strength / ids / mature
    spatial / shape / dimensions(dims) / size_error
```

含义：把“已知假目标”的位置集合当成一个刚性/半刚性结构，用相邻帧的匹配维持它们的 id；**新出现的框如果落在星座预测点上，就被标为 decoy**。字段里直接有：

```
is_decoy / is_proven_decoy / is_tentative_decoy
```

即假目标分“已证实 / 暂定”两级，暂定还需要多帧命中才升级，避免开局误杀真目标。

### 7.5 运动学评分（`MotionEncoder` + `MotionRanker`）

真目标与假目标的差别几乎只在“怎么动”。所以有一层**独立训练的小打分器**（权重文件 `models/identity_motion_v3_gemini4.json`，schema `motion-ranker-v1`，`LIE_IDENTITY_WEIGHTS`）：

特征（`expand_kinematic_features`，按代码顺序）：

```
v0..v4            速度序列
acc01..acc12..    加速度
jerk012/jerk123   加加速度
cos_01..cos_34    相邻位移夹角余弦（转向平滑度）
morph_short/long  形态变化（短/长窗口）
morph_to_d1/d2    形变量
ar_res0/ar_res1   长宽比残差
is_split / splits / starts / counts   分裂/新起点计数
f_idx / mean_conf / rel_conf           YOLO 置信度
```

打分器结构（`MotionRanker.load/predict`）：

```python
np.asarray → mean/std 归一化 → in_dim
gate.weight  +  resglu（残差 + GLU）
→ score（机会分，用于“谁是本体”排序）
```

`cos_theta`、`is_near_wall`、`heading_prior`、`enable_heading_prior`、`thresh_h`、`cos_min` 说明还有一层**方向先验**：真目标的运动方向连续，弹墙后方向反转，其余候选会出现“折返/瞬移”。

### 7.6 多假设与抗丢帧（`SpinOrbitBeamDecoder` / `SpinOrbitTracker`）

版本标记：`spin-orbit-v2.5-continuous-target`、`yolo-identity-v2-cpu3-startup-v2.7`、`baseline_v27_opencv_unmatched_target`（同一份代码支持多套基线，按版本切换）。

`SpinOrbitBeamDecoder` 的字段/方法：

```python
beam / pending_challengers / score / unseen / track_id / hits
fg_ratio / disp_span / recent_disp / v_stab
coast(dt)                # 丢帧滑行
_predict_bounce(dt)      # 竞技场边界弹墙预测（x_left/x_right/y_up/y_down）
_coast_vel_decay(rate)   # 滑行速度衰减
update_scale / output
```

`SpinOrbitTracker`：

```python
seed / update / coast / on_flash / set_registration / get_motion_support
_weighted_centroid / _solid_centroid
_slew_step(omega_base, omega_fast, max_slew, decay)   # 输出限速，防抖
```

即：候选不唯一时保留多条假设（beam），每条假设按“弹墙 + 惯性”外推，谁能连续被观测命中（`hits`、`recent_disp`、`v_stab`）就留下，其余淘汰；检出“卡住/跳变”时用 `r_expand`、`stuck_cnt`、`max_step` 逐步放宽半径重捕。

---

## 8. 输出与控鼠（真图形坐标 → 鼠标动作）

`TrackResult.center` 出来后进入 `UnifiedControls.act`，先过安全门（字段名即门禁语义）：

```
target_not_foreground      # 游戏窗口不在前台 → 不动
delivery_error / delivery_uncertain
allocated / reason / interrupted / user_interrupted
"鼠标跟随失败，已停用自动控制。"
mouse_control_enabled / auto_control
```

再往下的链路（`human_mouse` 开关控制是否启用前两级）：

```python
# 1) 拟人滤波：卡尔曼
HumanPursuitFilter:
    _kf_seed / _kf_clean / _reset_kf_state / reset_kf_stats / _res_scale
    _get_cursor            # 读当前真实指针位置（避免"瞬移"）
    tick_motion / update_observation / _update_target_velocity / step
    kf_summary

# 2) 弹道规划：多阶贝塞尔 + 非线性变速（界面文案一致）
HumanBallisticPlanner:
    plan_and_execute      # 分段：起步加速 → 中段匀速 → 末段减速/微调
    _is_interrupted

# 3) 节流：独立线程，按固定节拍下发，不阻塞检测线程
AsyncPursuitPacer:
    submit / _run / set_last_pos / consume_interrupted / disarm

# 4) 出口
GuardedMouse.move / click / _pacer_safety_check / reset_pursuit
  → 本地直控：SendInput（set_last_pos 记忆上一位置）
  → 脚本桥接：TCP NDJSON（127.0.0.1:24910）
  → 加密管道：UGP1 命名管道，256bit PSK
```

`ExternalIpcMouseSink._run_ballistic` 就是“管道模式”下的弹道执行器：它把滤波后的坐标**按段下发**，点击按 `slot / round_id` 对齐（对应界面 `/click` 的 slot 概念），并有 `clicks_sent / frames_sent / rejected_count` 统计。

`F7`（可改）触发 `interrupt_vks` → `blocked=True, reason='user_interrupted'`，立即交回控制权。

---

## 9. 关键参数总表（能确认 / 不能确认）

| 参数 | 值 | 状态 |
|---|---|---|
| YOLO 输入尺寸（shapes） | 512 × 768 | 确认（`models/MANIFEST.json`） |
| 模型档位 | 11s 旗舰（默认）/ 11n 极速 | 确认 |
| 精度 | PT=FP32/FP16（CUDA）；ONNX=FP32（DirectML/CPU） | 确认 |
| 开局倒计时 | 3 s | 确认（日志文案） |
| 预览帧率 | 30 FPS | 确认（界面） |
| 回放触发延迟 | 0.35 s | 确认（界面） |
| 双背景 | 国服浅色鹅卵石 / 国际服深色玄武岩 | 确认 |
| `max_lost_frames` / `min_session_frames` / `cooldown_duration_sec` | 未恢复 | 编译期常量 |
| 白/绿 HSV 阈值、`dup_thresh`、`max_step`、`max_slew`、`omega_base/fast`、`decay`、`sigma_decoy` | 存在但值未恢复 | 编译期常量 |
| 假目标置信/星座匹配容差 | 存在（`scores → costs`） | 值未恢复 |

> 想拿到这些数值，只能动态侧写（改代理/挂调试器/抓日志），静态这条路到头了——Nuitka 把常量落在 `.rdata` 的浮点池里，和函数地址混在一起。

---

## 10. 如果要自己复现，优先级建议

1. **先做“场景判定 + 对话框识别”**，这是触发正确性的 90%。国服用“顶部/底部灰占比 + 四角 patch 一致性 + 岩石纹理”三重投票，`require_both_chrome` 必须开，否则浅色 UI 会误触发。
2. **开局种子必须做**。不要一上来就靠 YOLO 置信度挑最高分——真假图形外观同源，静态置信度不可靠；必须抓住 spawn 瞬间的白/绿高光，并用 `initial_target_coverage` 做自检（覆盖率不足就直接放弃本局，别硬打）。
3. **身份保持用极坐标相位相关**，别用 IoU 关联。旋转 + 形变下 IoU 会漂，`warpPolar + FFT 相位相关 + TM_CCOEFF_NORMED` 是这套实现里最值钱的部分。
4. **假目标当成星座而不是逐帧分类**：建 id、用匈牙利维持、分 proven/tentative 两级升级。
5. **丢帧策略分三层**：短丢帧 → beam 内 coast（带速度衰减）；中丢帧 → 弹墙预测；长丢帧 → `r_expand` 半径扩张重捕 → 仍失败才判结束。
6. **控鼠不要追求“直达”**：KF → 多阶贝塞尔 → 节流线程，三级分开做，才能既稳又不被“人手轨迹”检测抓到。

---

## 11. 局限与风险

- 本文是**静态符号 + 字符串重建**，管线顺序可信，但**阈值不可信**，也没有逐行等价于原实现；请当作“架构级蓝图”而不是“可直接抄的源码”。
- 程序内建了完整性自校验（根目录/模型目录/运行库的符号链接与注入检测、模型信封签名、卡密硬件绑定），改文件极可能直接拒绝启动；不建议在安装目录上做实验。
- 蘑菇换位、数字测谎、授权与加密模型均不在本文范围内，也未做任何绕过尝试。
- 这类自动应答工具在多数区服属于违反用户协议的行为，封号风险自负。

---

## 附录：本文直接引用的原始字符串（节选）

```
uLie Detector dialog detected! 3s countdown...
uWaiting for mini-game spawn...
uMini-game #            u started! Target:
uTracking coasting (COAST)  Pos: (
u ended! Tracked   u frames in
uTrigger aborted (transient pulse of   u frames).
uTerminated:   u disabled mid-session.
uStandby ready for next mini-game.
uCooldown standby...
uCountdown expired. Standby ready.
uCountdown canceled: CMS light disabled.
uCountdown canceled: GMS dark disabled.
uAll shapes disabled.
u开局白色目标持续未被 YOLO 匹配，模型可能未覆盖该图形；已记录日志。
u已识别测谎测试成功确认框；   aawaiting_confirmation_close
u鼠标跟随失败，已停用自动控制。
spin-orbit-v2.5-continuous-target
yolo-identity-v2-cpu3-startup-v2.7
motion-ranker-v1        models/identity_motion_v3_gemini4.json
```
