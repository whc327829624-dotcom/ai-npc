"""
测试记忆系统 —— 关键记忆提取和存储。
"""
import pytest

from memory.store import (
    NPCMemory, MemoryStore, ConversationTurn,
    KeyMemory, KeyMemoryExtractor,
)


class TestKeyMemoryExtractor:
    """关键记忆提取器测试"""

    def setup_method(self):
        self.extractor = KeyMemoryExtractor(provider=None)  # 规则模式

    def test_extract_name(self):
        """提取'我叫xxx'模式。"""
        m = self.extractor.extract("你好，我叫李明", 1)
        assert m is not None
        assert m.topic == "名字"
        assert "李明" in m.content

    def test_extract_likes(self):
        """提取'我喜欢xxx'模式。"""
        m = self.extractor.extract("我喜欢吃苹果", 1)
        assert m is not None
        assert m.topic == "喜好"

    def test_extract_origin(self):
        """提取'我来自xxx'模式。"""
        m = self.extractor.extract("我从北方来", 1)
        assert m is not None
        assert m.topic == "来自"

    def test_no_key_info_returns_none(self):
        """没有有效信息时返回 None。"""
        m = self.extractor.extract("今天天气真好啊", 1)
        assert m is None

    def test_extract_with_turn_number(self):
        """提取的记忆包含正确的回合数。"""
        m = self.extractor.extract("我叫小红", 7)
        assert m is not None
        assert m.turn == 7


class TestNPCMemory:
    """NPC 记忆数据结构测试"""

    def test_add_turn_and_recent_history(self):
        """添加对话轮次，recent_history 返回最近 N 条。"""
        npc = NPCMemory(name="test", role="test", location="test")
        for i in range(15):
            npc.add_turn(ConversationTurn(speaker="player", content=f"msg{i}"))
        recent = npc.recent_history(10)
        assert len(recent) == 10
        assert recent[0].content == "msg5"
        assert recent[-1].content == "msg14"

    def test_key_memory_limit(self):
        """关键记忆不超过 config.MAX_KEY_MEMORIES 条。"""
        import config
        npc = NPCMemory(name="test", role="test", location="test")
        for i in range(10):
            npc.add_key_memory(KeyMemory(topic=f"t{i}", content=f"c{i}", turn=i))
        assert len(npc.key_memories) == config.MAX_KEY_MEMORIES

    def test_key_memory_context_format(self):
        """key_memory_context 返回可注入 Prompt 的格式。"""
        npc = NPCMemory(name="test", role="test", location="test")
        npc.add_key_memory(KeyMemory(topic="名字", content="小明", turn=1))
        ctx = npc.key_memory_context
        assert "名字" in ctx
        assert "小明" in ctx
        assert "已知" in ctx


class TestMemoryStore:
    """持久化存储测试"""

    def test_save_and_load(self, tmp_path):
        """保存后能正确加载。"""
        store = MemoryStore(data_dir=str(tmp_path))
        npc = store.create_npc(name="莫里斯", role="炼金术士", location="翡翠镇",
                               backstory="天才炼金术士", personality="刻薄")
        npc.add_turn(ConversationTurn(speaker="player", content="你好"))
        npc.add_turn(ConversationTurn(speaker="npc", content="啧。什么事？"))
        npc.add_key_memory(KeyMemory(topic="名字", content="小明", turn=1))

        store.save(npc, npc_id="test_npc")

        loaded = store.load("test_npc")
        assert loaded is not None
        assert loaded.name == "莫里斯"
        assert len(loaded.conversation_history) == 2
        assert len(loaded.key_memories) == 1

    def test_load_nonexistent_returns_none(self, tmp_path):
        """加载不存在的文件返回 None。"""
        store = MemoryStore(data_dir=str(tmp_path))
        assert store.load("nonexistent") is None
