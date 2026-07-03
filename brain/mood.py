"""
心情状态机 —— 驱动 NPC 的情绪变化，影响对话语气。
完全独立于 LLM 调用，在任何 Provider 下均生效。

支持从 NPC 模板的 mood_profile 自定义每个角色的心情参数。
"""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Any

import config


# ═══════════════════════════════════════════════════════════════
# 心情状态枚举
# ═══════════════════════════════════════════════════════════════

class MoodTier(Enum):
    CHEERFUL = auto()
    NEUTRAL = auto()
    GRUMPY = auto()
    IRRITATED = auto()


@dataclass
class MoodSnapshot:
    value: int
    tier: MoodTier
    label: str
    tone_modifier: str


_LABEL_TABLE = {
    MoodTier.CHEERFUL:  "心情不错 😏",
    MoodTier.NEUTRAL:   "还行吧 😐",
    MoodTier.GRUMPY:    "有点烦了 😤",
    MoodTier.IRRITATED: "快要爆炸了 🤬",
}


class MoodEngine:
    """
    心情状态机。

    每个 NPC 可以通过 JSON 模板中的 mood_profile 自定义参数：
      - decay_per_turn / bump_positive / penalty_negative
      - threshold_cheerful / neutral / irritated
    """

    _DEFAULTS = {
        "decay_per_turn": config.MOOD_DECAY_PER_TURN,
        "bump_positive": config.MOOD_BUMP_POSITIVE,
        "penalty_negative": config.MOOD_PENALTY_NEGATIVE,
        "threshold_cheerful": config.MOOD_THRESHOLD_CHEERFUL,
        "threshold_neutral": config.MOOD_THRESHOLD_NEUTRAL,
        "threshold_irritated": config.MOOD_THRESHOLD_IRRITATED,
    }

    def __init__(self, initial_mood: int = 60):
        self.value = max(0, min(100, initial_mood))
        self.custom_profile: dict[str, Any] = {}
        self._tier_cache = self._compute_tier()
        self._consecutive_offenses = 0
        self._last_change_reason = ""

    def evaluate(self, player_input: str) -> MoodSnapshot:
        sentiment = self._analyze_sentiment(player_input)
        delta = self._calculate_delta(sentiment)
        old_tier = self.tier
        self.value = max(0, min(100, self.value + delta))
        self._tier_cache = self._compute_tier()
        arrow = "↑" if delta > 0 else ("↓" if delta < 0 else "→")
        self._last_change_reason = (
            f"{arrow}{abs(delta):d} (sentiment={sentiment})  {old_tier.name}→{self.tier.name}"
        )
        return self.snapshot

    @property
    def snapshot(self) -> MoodSnapshot:
        c = self.custom_profile
        tone = self._select_tone(c)
        return MoodSnapshot(
            value=self.value, tier=self.tier,
            label=self.label, tone_modifier=tone,
        )

    @property
    def tier(self) -> MoodTier:
        return self._tier_cache

    @property
    def label(self) -> str:
        return _LABEL_TABLE[self.tier]

    @property
    def last_change_reason(self) -> str:
        return self._last_change_reason

    def _p(self, key: str) -> int:
        return self.custom_profile.get(key, self._DEFAULTS.get(key, 0))

    def _compute_tier(self) -> MoodTier:
        if self.value > self._p("threshold_cheerful"):
            return MoodTier.CHEERFUL
        elif self.value > self._p("threshold_neutral"):
            return MoodTier.NEUTRAL
        elif self.value > self._p("threshold_irritated"):
            return MoodTier.GRUMPY
        else:
            return MoodTier.IRRITATED

    def _select_tone(self, profile: dict) -> str:
        speech = profile.get("speech_style", {})
        if speech:
            tier_map = {
                MoodTier.CHEERFUL: speech.get("good_mood", ""),
                MoodTier.NEUTRAL: speech.get("normal", ""),
                MoodTier.GRUMPY: speech.get("bad_mood", ""),
                MoodTier.IRRITATED: speech.get("furious", ""),
            }
            tone = tier_map.get(self.tier, "")
            if tone:
                return tone
        return _DEFAULT_TONES.get(self.tier, "")

    def _analyze_sentiment(self, text: str) -> str:
        t = text.lower()
        neg = sum(1 for w in config.NEGATIVE_WORDS if w in t)
        pos = sum(1 for w in config.POSITIVE_WORDS if w in t)
        if neg > pos:
            return "negative"
        elif pos > neg:
            return "positive"
        return "neutral"

    def _calculate_delta(self, sentiment: str) -> int:
        delta = -self._p("decay_per_turn")
        if sentiment == "negative":
            self._consecutive_offenses += 1
            mult = 1.0 + (self._consecutive_offenses - 1) * 0.5
            delta -= int(self._p("penalty_negative") * mult)
        elif sentiment == "positive":
            self._consecutive_offenses = 0
            delta += self._p("bump_positive")
        else:
            if self._consecutive_offenses > 0 and self.value < 50:
                self._consecutive_offenses = max(0, self._consecutive_offenses - 1)
        return delta

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value, "tier": self.tier.name,
            "label": self.label, "consecutive_offenses": self._consecutive_offenses,
        }

    def __repr__(self) -> str:
        return f"MoodEngine(value={self.value}, tier={self.tier.name})"


_DEFAULT_TONES = {
    MoodTier.CHEERFUL:  "你今天心情不错。虽然嘴上还是不饶人，但语气里多了一丝难得的愉悦。",
    MoodTier.NEUTRAL:   "你今天心情尚可。维持正常的风格。",
    MoodTier.GRUMPY:    "你今天心情不太好。语气更刻薄，动不动就翻白眼、叹气。",
    MoodTier.IRRITATED: "你今天心情极差，随时可能爆炸。回答极端不耐烦，句句带刺。",
}
