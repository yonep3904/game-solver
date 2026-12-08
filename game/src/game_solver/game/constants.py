"""ゲームの競技設定。"""

from __future__ import annotations

from typing import Final

##################################
# ゲームのルールに関する定数
##################################

# 盤面サイズ（横）
BOARD_WIDTH: Final[int] = 10

# 盤面サイズ（縦）
BOARD_HEIGHT: Final[int] = 10

# ターン数
TURN_LIMIT: Final[int] = 25

##################################
# 提出規則に関する定数
##################################

# solve の呼び出しから操作列の具体化までを計測する、1ゲームの解答時間枠。
SOLVER_TIME_LIMIT_SEC: Final[float] = 3.0

# プロセス起動、提出ファイルの読み込み、インスタンス化に許す時間枠。
SOLVER_SETUP_LIMIT_SEC: Final[float] = 5.0

# 親プロセスで解答を待つ際の、プロセス間通信とスケジューリングの猶予。
SOLVER_WATCHDOG_GRACE_SEC: Final[float] = 0.5
