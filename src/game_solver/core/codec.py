"""オブジェクトをプロセス間で受け渡すための変換契約。"""

from __future__ import annotations

from typing import Protocol

type JsonValue = (
    bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None
)


class Codec[T](Protocol):
    """オブジェクトと JSON で転送できる値を相互に変換する。"""

    def encode(self, action: T) -> JsonValue:
        """操作を変換する。扱えない操作には ValueError を送出する。"""
        ...

    def decode(self, value: object) -> T:
        """受信した値を検証して操作に戻す。不正な値には ValueError を送出する。"""
        ...
