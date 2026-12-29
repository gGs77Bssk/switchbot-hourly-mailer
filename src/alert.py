"""しきい値アラートの判定と状態保存."""

import json
from pathlib import Path

RH_HIGH = 70.0  # 相対湿度がこの値を超えたらアラート (%)
AH_LOW = 9.0  # 絶対湿度がこの値を下回ったらアラート (g/m³)

# 境界付近の上下で何度も鳴らないよう、ここまで戻ったら「解除」とみなす
RH_CLEAR = 68.0
AH_CLEAR = 9.2


def evaluate(
    relative_humidity: float, absolute_humidity: float, active: set[str]
) -> tuple[list[str], set[str]]:
    """新しく発生したアラートの文面と、更新後の継続中アラートを返す."""
    messages: list[str] = []
    now_active: set[str] = set()

    if relative_humidity > RH_HIGH:
        now_active.add("rh_high")
        if "rh_high" not in active:
            messages.append(
                f"相対湿度が{RH_HIGH:g}%を超えました (現在 {relative_humidity}%)"
            )
    elif "rh_high" in active and relative_humidity > RH_CLEAR:
        now_active.add("rh_high")

    if absolute_humidity < AH_LOW:
        now_active.add("ah_low")
        if "ah_low" not in active:
            messages.append(
                f"絶対湿度が{AH_LOW:g}g/m³を下回りました (現在 {absolute_humidity}g/m³)"
            )
    elif "ah_low" in active and absolute_humidity < AH_CLEAR:
        now_active.add("ah_low")

    return messages, now_active


def load_active(path: Path) -> set[str]:
    """前回の継続中アラートを読む. 無い・壊れている場合は空 (= 鳴らす側に倒す)."""
    try:
        return set(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


def save_active(path: Path, active: set[str]) -> None:
    """継続中アラートを保存する."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(active)), encoding="utf-8")
