"""Arcade のスプライトバッチで夜の配電盤を描く。"""

from math import cos, radians, sin
from typing import Final

import arcade
from arcade import Sprite, SpriteList, SpriteSolidColor

from game_solver.game import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    BatteryFacility,
    EmergencyFacility,
    Facility,
    PowerPlant,
    Problem,
    Wire,
)

from ..logic import BoardView, TurnEffects
from ..logic.board_analysis import DIRECTIONS
from .interface import (
    ACCENT_COLOR,
    CURSOR_COLOR,
    EFFECT_TEXTURE_COLOR,
    EMERGENCY_BADGE_COLOR,
    EMERGENCY_BADGE_TEXT_COLOR,
    EMERGENCY_COLOR,
    EMPTY_TILE_COLOR,
    INACTIVE_COLOR,
    MUTED_TEXT_COLOR,
    NODE_BACKGROUND_COLOR,
    OCCUPIED_TILE_COLOR,
    POWERED_COLOR,
    RGB,
    STORED_COLOR,
    TEXT_COLOR,
    UNPOWERED_COLOR,
    WARNING_COLOR,
    Labels,
)
from .lighting import Lighting, TileLight

# 盤面の描画領域
BOARD_AREA: Final = arcade.LBWH(53, 65, 681, 576)
_DETAIL_LABEL: Final = (53, 687, 11)

# 接続口のビットと、右向きを起点とした時計回りの角度
_DIRECTIONS: Final = ((RIGHT, 0), (DOWN, 90), (LEFT, 180), (UP, 270))

# 通電マスの発光スプライト
_HALO_TEXTURE_SIZE: Final = 128
_HALO_REFERENCE_SIZE: Final = 95
_HALO_ALPHA: Final = 94
_MAX_HALO_INTENSITY: Final = 1.5

# タイルの背景色、隙間、選択枠
_TILE_GAP: Final = 3
_TILE_OUTLINE_INSET: Final = 6
_LOSS_CURSOR_OUTLINE_INSET: Final = 10
_TILE_OUTLINE_STROKE: Final = 1
_SELECTION_STROKE: Final = 2

# 配線の太さと、マス境界まで描くための補正
_WIRE_WIDTH: Final = 5
_WIRE_CENTER_OFFSET: Final = 0.25
_WIRE_OVERLAP: Final = _WIRE_WIDTH / 2

# 発電所・施設の円形アイコンと接続線
_NODE_RADIUS_RATIO: Final = 0.35
_NODE_OUTLINE_STROKE_RATIO: Final = 0.12
_PLANT_ICON_MIN_SCALE: Final = 3
_PLANT_ICON_SCALE_DIVISOR: Final = 3
# 前半の頂点をマスの中心に対して反転し、180度回転対称の稲妻を作る
_PLANT_ICON_HALF_POINTS: Final = ((0.75, 2), (-1.45, -0.30), (-0.20, -0.30))
_PLANT_ICON_POINTS: Final = (
    *_PLANT_ICON_HALF_POINTS,
    *((-x, -y) for x, y in _PLANT_ICON_HALF_POINTS),
)
_FACILITY_FONT_MIN: Final = 9
_FACILITY_FONT_RATIO: Final = 0.26

# 蓄電ゲージと蓄電施設の目印
_CHARGE_SEGMENT_MAX_GAP: Final = 8
_CHARGE_SEGMENT_GAP_RATIO: Final = 0.12
_BATTERY_MARK_OFFSET_RATIO: Final = 0.34
_BATTERY_MARK_RADIUS_RATIO: Final = 0.05
_BATTERY_MARK_MAX_RADIUS: Final = 3

# 緊急施設の締め切りバッジとボーナス点
_EMERGENCY_BADGE_OFFSET_RATIO: Final = 0.36
_EMERGENCY_BADGE_RADIUS_RATIO: Final = 0.22
_EMERGENCY_BADGE_MIN_RADIUS: Final = 8
_EMERGENCY_BADGE_SEGMENTS: Final = 32
_EMERGENCY_BADGE_CHAR_WIDTH_RATIO: Final = 0.82
_EMERGENCY_BADGE_PADDING: Final = 2

# 等倍の文字描画で生じる水平方向のずれを桁数の偶奇に応じて補正する
_EMERGENCY_BADGE_ODD_DIGIT_X_OFFSET: Final = -0.75
_EMERGENCY_BADGE_EVEN_DIGIT_X_OFFSET: Final = -0.25
_EMERGENCY_BONUS_X_RATIO: Final = 0.44
_EMERGENCY_BONUS_Y_RATIO: Final = 0.27
_EMERGENCY_FONT_MIN: Final = 9
_EMERGENCY_FONT_RATIO: Final = 0.24


def _mix(a: RGB, b: RGB, fraction: float) -> RGB:
    """光の強さに応じて消灯色から発光色へ補間する。"""

    t = min(1, fraction)
    return (
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    )


class BoardRenderer:
    """固定盤面のスプライトを保持し、タイルごとの照明と角度を更新する。"""

    def __init__(self, problem: Problem) -> None:
        """盤面を描画領域の中央に配置し、再利用するスプライトを作る。"""

        self.problem = problem

        self.lighting = Lighting()
        self.labels = Labels()

        # 盤面サイズに応じてマスの一辺の長さと座標を決める
        self.cell_size = int(
            min(BOARD_AREA.width / problem.width, BOARD_AREA.height / problem.height)
        )
        self.left = BOARD_AREA.x - self.cell_size * problem.width / 2
        self.top = BOARD_AREA.y + self.cell_size * problem.height / 2

        # 各タイルの背景、発光、配線のスプライト
        self.backgrounds: SpriteList[Sprite] = SpriteList()
        self.halos: SpriteList[Sprite] = SpriteList()
        self.traces: SpriteList[Sprite] = SpriteList()

        # 座標からスプライトを参照するための辞書
        self.wires: dict[tuple[int, int], tuple[Sprite, ...]] = {}
        self.lamps: dict[tuple[int, int], Sprite] = {}

        # 発光用のテクスチャを全マスで共有する
        halo = arcade.make_soft_circle_texture(_HALO_TEXTURE_SIZE, EFFECT_TEXTURE_COLOR)

        for y, row in enumerate(problem.board):
            for x, cell in enumerate(row):
                cx, cy = self.center(x, y)

                size = self.cell_size - _TILE_GAP
                background = SpriteSolidColor(
                    size,
                    size,
                    cx,
                    cy,
                    OCCUPIED_TILE_COLOR if cell is not None else EMPTY_TILE_COLOR,
                )
                self.backgrounds.append(background)

                if cell is None:
                    continue

                lamp = Sprite(
                    halo,
                    scale=self.cell_size / _HALO_REFERENCE_SIZE,
                    center_x=cx,
                    center_y=cy,
                )
                self.halos.append(lamp)
                self.lamps[x, y] = lamp

                # 回転で接続口が変わるため、配線の四方向分を確保する
                if isinstance(cell, Wire):
                    traces = tuple(
                        SpriteSolidColor(self.cell_size // 2, _WIRE_WIDTH)
                        for _ in _DIRECTIONS
                    )
                    self.traces.extend(traces)
                    self.wires[x, y] = traces

    def center(self, x: int, y: int) -> tuple[float, float]:
        """盤面座標から画面上のマス中心を返す。"""

        cx = self.left + (x + 0.5) * self.cell_size
        cy = self.top - (y + 0.5) * self.cell_size

        return cx, cy

    def position_at(self, x: float, y: float) -> tuple[int, int] | None:
        """盤内のクリック位置を行列座標に変換する。"""

        col = int((x - self.left) // self.cell_size)
        row = int((self.top - y) // self.cell_size)

        return (
            (col, row)
            if 0 <= col < self.problem.width and 0 <= row < self.problem.height
            else None
        )

    def draw(
        self,
        board: BoardView,
        effects: TurnEffects | None,
    ) -> None:
        """盤面の表示状態を使ってタイル、配線、施設を描く。

        以下のレイヤー順に描画する:
        1. タイルの背景
        2. 発光の加算合成
        3. 配線の描画
        4. 電源・施設のアイコン・文字
        5. 回転手・消灯予定・操作対象の枠
        """

        self.lighting.update(board, effects)
        self.backgrounds.draw()

        # 発光と配線のスプライトを現在の表示状態に合わせる
        for (x, y), lamp in self.lamps.items():
            light = self.lighting.tile(x, y)
            lamp.color = light.color
            lamp.alpha = round(_HALO_ALPHA * min(_MAX_HALO_INTENSITY, light.intensity))

            if (x, y) in self.wires:
                pose = board.wire_at(x, y)
                self._wire(x, y, pose.mask, pose.clockwise_degrees, light)

        # 発光の加算合成・その上に配線を描画
        ctx = arcade.get_window().ctx
        self.halos.draw(blend_function=(ctx.SRC_ALPHA, ctx.ONE))
        self.traces.draw()

        # 施設アイコンと回転プレビュー・消灯予定・操作対象の枠を重ねる
        for x, y in self.lamps:
            cell = self.problem.board[y][x]
            light = self.lighting.tile(x, y)

            if cell is not None and not isinstance(cell, Wire):
                self._node(x, y, cell, light)

            # プレイ中の回転候補や履歴閲覧中の確定した回転手を強調する
            if (x, y) in (board.preview_position, board.action_position):
                self._outline(x, y, ACCENT_COLOR, _SELECTION_STROKE)
                continue

            # 消灯予定のマスが操作対象の場合は二重の枠で両方の状態を示す
            is_cursor = (x, y) == board.cursor_position
            if light.losing:
                self._outline(
                    x,
                    y,
                    WARNING_COLOR,
                    _TILE_OUTLINE_STROKE,
                    inset=_LOSS_CURSOR_OUTLINE_INSET
                    if is_cursor
                    else _TILE_OUTLINE_INSET,
                )
            if is_cursor:
                self._outline(x, y, CURSOR_COLOR, _TILE_OUTLINE_STROKE)

    def draw_detail(self, position: tuple[int, int] | None) -> None:
        """マウスが指す施設の得点と特殊条件を画面上部に描く。"""

        if position is None:
            return

        x, y = position
        cell = self.problem.board[y][x]
        match cell:
            case EmergencyFacility(points=points, bonus=reward, deadline=deadline):
                emergency = self.lighting.board.emergency_at(x, y, deadline)
                if self.lighting.emergency_remaining(x, y, emergency):
                    caption = f"Emergency  ·  {points} pt/turn  ·  First power by turn {deadline}: +{reward}"
                else:
                    caption = f"Facility  ·  {points} pt/turn"
            case BatteryFacility(points=points, capacity=capacity):
                caption = (
                    f"Battery  ·  {points} pt/turn  ·  Stores {capacity} turns of power"
                )
            case Facility(points=points):
                caption = f"Facility  ·  {points} pt/turn"
            case _:
                return

        self.labels.draw("detail", caption, *_DETAIL_LABEL, MUTED_TEXT_COLOR)

    def _outline(
        self,
        x: int,
        y: int,
        color: RGB,
        width: int,
        *,
        inset: int = _TILE_OUTLINE_INSET,
    ) -> None:
        """指定マスの内側に枠を描く。"""

        cx, cy = self.center(x, y)
        size = self.cell_size - inset
        arcade.draw_rect_outline(arcade.XYWH(cx, cy, size, size), color, width)

    def _wire(self, x: int, y: int, mask: int, angle: float, light: TileLight) -> None:
        """接続口のマスクと表示角度に合わせて配線を配置する。"""

        cx, cy = self.center(x, y)
        color = _mix(UNPOWERED_COLOR, light.color, light.intensity)

        for sprite, (bit, degrees) in zip(self.wires[x, y], _DIRECTIONS, strict=True):
            sprite.visible = bool(mask & bit)

            if sprite.visible:
                # 基準角度 + 回転角度 により配線の向き、位置、長さを決める
                bearing = degrees + angle
                theta = radians(bearing)

                # 回転途中でも線の端が正方形のマス境界に届くよう長さを補正する
                offset = (
                    self.cell_size
                    * _WIRE_CENTER_OFFSET
                    / max(abs(cos(theta)), abs(sin(theta)))
                )

                # Arcade では、スプライトの中心を軸に回転する
                # 中心側を配線幅の半分だけ伸ばし、L 字の角を埋める
                center_offset = offset - _WIRE_OVERLAP / 2
                sprite.position = (
                    cx + center_offset * cos(theta),
                    cy - center_offset * sin(theta),
                )
                sprite.width = offset * 2 + _WIRE_OVERLAP
                sprite.angle = bearing
                sprite.color = color

    def _node(
        self,
        x: int,
        y: int,
        cell: PowerPlant | Facility | BatteryFacility | EmergencyFacility,
        light: TileLight,
    ) -> None:
        """施設や発電所のアイコン、接続線、補助表示を描く。"""

        cx, cy = self.center(x, y)
        radius = self.cell_size * _NODE_RADIUS_RATIO
        stroke = min(_WIRE_WIDTH, self.cell_size * _NODE_OUTLINE_STROKE_RATIO)
        color = _mix(UNPOWERED_COLOR, light.color, light.intensity)

        # 通電中の隣接配線に向けてアイコンからマス境界まで接続線を描く
        if self.lighting.board.power_diff[y][x].is_powered():
            for dx, dy, _, inlet in DIRECTIONS:
                nx, ny = x + dx, y + dy

                if not (0 <= nx < self.problem.width and 0 <= ny < self.problem.height):
                    continue

                mask = self.lighting.board.wire_mask_at(nx, ny)
                if mask & inlet and self.lighting.board.power_diff[ny][nx].is_powered():
                    wire_light = self.lighting.tile(nx, ny)
                    arcade.draw_line(
                        cx,
                        cy,
                        cx + dx * self.cell_size / 2,
                        cy - dy * self.cell_size / 2,
                        _mix(UNPOWERED_COLOR, wire_light.color, wire_light.intensity),
                        _WIRE_WIDTH,
                    )

        # 円形のアイコンに発電所の稲妻または施設の基本点を載せる
        arcade.draw_circle_filled(cx, cy, radius, NODE_BACKGROUND_COLOR)
        if isinstance(cell, BatteryFacility):
            self._battery_ring(x, y, radius, stroke, cell.capacity, color)
        else:
            arcade.draw_circle_outline(cx, cy, radius, color, stroke)

        if isinstance(cell, PowerPlant):
            t = max(_PLANT_ICON_MIN_SCALE, radius / _PLANT_ICON_SCALE_DIVISOR)
            arcade.draw_polygon_filled(
                [(cx + dx * t, cy + dy * t) for dx, dy in _PLANT_ICON_POINTS],
                POWERED_COLOR,
            )
            return

        self.labels.draw(
            f"{x}:{y}",
            str(cell.points),
            cx,
            cy,
            max(_FACILITY_FONT_MIN, self.cell_size * _FACILITY_FONT_RATIO),
            TEXT_COLOR if light.intensity else MUTED_TEXT_COLOR,
            mono=True,
            bold=True,
            anchor_x="center",
        )

        if isinstance(cell, BatteryFacility):
            self._battery_mark(cx, cy)
        elif isinstance(cell, EmergencyFacility):
            emergency = self.lighting.board.emergency_at(x, y, cell.deadline)
            remaining = self.lighting.emergency_remaining(x, y, emergency)
            if remaining:
                self._emergency_labels(x, y, remaining, cell.bonus)

    def _battery_mark(self, cx: float, cy: float) -> None:
        """マスの左上に蓄電施設を示す黄色の点を添える。"""

        offset = self.cell_size * _BATTERY_MARK_OFFSET_RATIO
        arcade.draw_circle_filled(
            cx - offset,
            cy + offset,
            min(
                _BATTERY_MARK_MAX_RADIUS,
                self.cell_size * _BATTERY_MARK_RADIUS_RATIO,
            ),
            STORED_COLOR,
        )

    def _emergency_labels(self, x: int, y: int, remaining: int, bonus: int) -> None:
        """右上に残りターン数、右下に未獲得のボーナス点を表示する。"""

        cx, cy = self.center(x, y)
        size = max(_EMERGENCY_FONT_MIN, self.cell_size * _EMERGENCY_FONT_RATIO)
        self._deadline_badge(x, y, remaining, size)

        # ボーナス点は円枠と多少重なる位置に大きめの文字で表示する
        self.labels.draw(
            f"{x}:{y}:bonus",
            f"+{bonus}",
            cx + self.cell_size * _EMERGENCY_BONUS_X_RATIO,
            cy - self.cell_size * _EMERGENCY_BONUS_Y_RATIO,
            size,
            EMERGENCY_COLOR,
            mono=True,
            bold=True,
            anchor_x="right",
        )

    def _deadline_badge(self, x: int, y: int, remaining: int, size: float) -> None:
        """マスの右上に、残りターン数を白文字の赤い通知バッジで描く。"""

        cx, cy = self.center(x, y)
        offset = self.cell_size * _EMERGENCY_BADGE_OFFSET_RATIO
        bx, by = cx + offset, cy + offset
        radius = max(
            _EMERGENCY_BADGE_MIN_RADIUS, self.cell_size * _EMERGENCY_BADGE_RADIUS_RATIO
        )
        text = str(remaining)

        # 桁数が増えたときは円の左右を伸ばし、数字を収める
        half_width = max(
            radius,
            len(text) * size * _EMERGENCY_BADGE_CHAR_WIDTH_RATIO / 2
            + _EMERGENCY_BADGE_PADDING,
        )
        extension = half_width - radius
        if extension > 0:
            arcade.draw_rect_filled(
                arcade.XYWH(bx, by, extension * 2, radius * 2), EMERGENCY_BADGE_COLOR
            )
            arcade.draw_circle_filled(
                bx - extension,
                by,
                radius,
                EMERGENCY_BADGE_COLOR,
                num_segments=_EMERGENCY_BADGE_SEGMENTS,
            )
        arcade.draw_circle_filled(
            bx + extension,
            by,
            radius,
            EMERGENCY_BADGE_COLOR,
            num_segments=_EMERGENCY_BADGE_SEGMENTS,
        )

        text_x_offset = (
            _EMERGENCY_BADGE_ODD_DIGIT_X_OFFSET
            if len(text) % 2
            else _EMERGENCY_BADGE_EVEN_DIGIT_X_OFFSET
        )
        self.labels.draw(
            f"{x}:{y}:deadline",
            text,
            bx + text_x_offset,
            by,
            size,
            EMERGENCY_BADGE_TEXT_COLOR,
            mono=True,
            bold=True,
            anchor_x="center",
        )

    def _battery_ring(
        self,
        x: int,
        y: int,
        radius: float,
        stroke: float,
        capacity: int,
        color: RGB,
    ) -> None:
        """12時方向から時計回りに蓄電容量分の区画を描く。"""

        cx, cy = self.center(x, y)
        charge = self.lighting.charge(x, y)
        sector = 360 / capacity
        gap = min(_CHARGE_SEGMENT_MAX_GAP, sector * _CHARGE_SEGMENT_GAP_RATIO)

        # 扇形を並べ、中央を塗り直してドーナツ状のゲージにする
        for index in range(capacity):
            end = 450 - index * sector
            arcade.draw_arc_filled(
                cx,
                cy,
                radius * 2,
                radius * 2,
                color if index < charge else INACTIVE_COLOR,
                end - sector + gap / 2,
                end - gap / 2,
                num_segments=max(128, capacity * 32),
            )
        arcade.draw_circle_filled(cx, cy, radius - stroke, NODE_BACKGROUND_COLOR)
