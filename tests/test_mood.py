"""
测试心情状态机 —— 不依赖外部 API，纯规则引擎测试。
"""
import pytest

from brain.mood import MoodEngine, MoodTier, MoodSnapshot


class TestMoodEngine:
    """心情引擎单元测试"""

    def test_initial_mood(self):
        """初始心情值正确，tier 为 NEUTRAL。"""
        mood = MoodEngine(initial_mood=60)
        assert mood.value == 60
        assert mood.tier == MoodTier.NEUTRAL

    def test_positive_input_raises_mood(self):
        """正面词汇提升心情值。"""
        mood = MoodEngine(initial_mood=60)
        prev = mood.value
        mood.evaluate("谢谢你，你真是太厉害了！")
        assert mood.value > prev, f"心情应该上升，实际: {prev} → {mood.value}"

    def test_negative_input_lowers_mood(self):
        """负面词汇降低心情值。"""
        mood = MoodEngine(initial_mood=60)
        prev = mood.value
        mood.evaluate("你这个傻逼，滚开！")
        assert mood.value < prev, f"心情应该下降，实际: {prev} → {mood.value}"

    def test_neutral_input_causes_decay(self):
        """中性输入只触发自然衰减。"""
        mood = MoodEngine(initial_mood=60)
        prev = mood.value
        mood.evaluate("今天的天气不错。")
        assert mood.value <= prev, "中性输入应该 ≤ 初始值（有自然衰减）"

    def test_consecutive_offenses_compound(self):
        """连续辱骂使惩罚递增。"""
        mood = MoodEngine(initial_mood=60)
        # 第一次辱骂
        mood.evaluate("你这个笨蛋")
        v1 = mood.value
        # 第二次辱骂 —— 惩罚应更大
        mood.evaluate("你这废物滚远点")
        v2 = mood.value
        # 第二次下降量应该 ≥ 第一次
        drop1 = 60 - v1
        drop2 = v1 - v2
        assert drop2 >= drop1, f"连续惩罚应递增: drop1={drop1}, drop2={drop2}"

    def test_mood_tier_transitions(self):
        """心情跨越阈值时 tier 正确切换。"""
        mood = MoodEngine(initial_mood=76)  # CHEERFUL
        assert mood.tier == MoodTier.CHEERFUL

        # 多次负面输入推至 IRRITATED
        for _ in range(8):
            mood.evaluate("滚")
        assert mood.tier in (MoodTier.GRUMPY, MoodTier.IRRITATED)

    def test_snapshot_contains_all_fields(self):
        """MoodSnapshot 包含 value, tier, label, tone_modifier。"""
        mood = MoodEngine(initial_mood=60)
        snap = mood.snapshot
        assert isinstance(snap, MoodSnapshot)
        assert 0 <= snap.value <= 100
        assert snap.tier in MoodTier
        assert len(snap.label) > 0
        assert len(snap.tone_modifier) > 0

    def test_mood_clamped_to_range(self):
        """心情值不会超出 0-100 范围。"""
        mood = MoodEngine(initial_mood=100)
        # 正面输入不会超 100
        mood.evaluate("谢谢谢谢你是天才大师厉害棒赞")
        assert mood.value <= 100

        # 大量负面输入不会低于 0
        mood2 = MoodEngine(initial_mood=0)
        for _ in range(10):
            mood2.evaluate("滚滚滚滚滚废物傻逼")
        assert mood2.value >= 0
