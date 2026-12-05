"""测谎小游戏 [S2/五重寻真] —— 独立子包。

过渡期约定（2026-12-04 重构）
--------------------------------
旧实现 `core/lie.py` 已改名为 `core/lie_legacy.py`：Python 里同级同时存在
`core/lie/`（包）和 `core/lie.py`（模块）时，**包会遮蔽模块**，导致所有
`from core.lie import ArenaLocator` 全部找不到名字。改名 + 下面这行转发，
保证外部老代码（tools/probe_lie.py、data/fixtures/*）一行都不用改。

新包全部验收通过后，把下面 `from core.lie_legacy import *` 这行和
`core/lie_legacy.py` 一起删掉即可干净收尾。
"""

from core.lie_legacy import *          # noqa: F401,F403  ← 过渡期兜底，验收后删

from .schema import Cand, TargetLock, TrackState          # noqa: F401
from .stabilizer import Stabilizer                        # noqa: F401
from .beam import BeamFilter                              # noqa: F401
from .servo import MouseServo                             # noqa: F401
from .detector import (DiscMatchDetector, NullDetector,  # noqa: F401
                       TruthDetector, YoloDetector)
from .tracker import DiscTracker2                         # noqa: F401
from .stage_seed import StageManager, StageOut            # noqa: F401
from .pipeline import LiePipeline                         # noqa: F401
