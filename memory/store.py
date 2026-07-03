"""
数据存储模块 —— 管理 NPC 的背景故事、对话历史与玩家档案。
所有持久化数据通过此模块读写，可替换为数据库或向量存储。
"""

from dataclasses import dataclass, field
from typing import Any
import json
import os
import re

import config


@dataclass
class ConversationTurn:
    speaker: str
    content: str
    emotion: str = ""


@dataclass
class KeyMemory:
    topic: str
    content: str
    turn: int


@dataclass
class NPCMemory:
    name: str
    role: str
    location: str
    world_setting: str = ""
    backstory: str = ""
    personality: str = ""
    knowledge_base: list[str] = field(default_factory=list)
    conversation_history: list[ConversationTurn] = field(default_factory=list)
    key_memories: list[KeyMemory] = field(default_factory=list)

    def add_turn(self, turn: ConversationTurn) -> None:
        self.conversation_history.append(turn)

    def recent_history(self, n: int = 10) -> list[ConversationTurn]:
        return self.conversation_history[-n:]

    def add_key_memory(self, memory: KeyMemory) -> None:
        """添加关键记忆，超过 config.MAX_KEY_MEMORIES 条时自动淘汰最旧的。"""
        self.key_memories.append(memory)
        if len(self.key_memories) > config.MAX_KEY_MEMORIES:
            self.key_memories.pop(0)

    @property
    def key_memory_context(self) -> str:
        if not self.key_memories:
            return ""
        lines = ["[关于面前这位玩家，你已知的信息:]"]
        for m in self.key_memories:
            lines.append(f"- {m.topic}: {m.content}")
        return "\n".join(lines)


class KeyMemoryExtractor:
    RULE_PATTERNS: list[tuple[str, str]] = [
        (r"我叫(.{1,10}?)(?:[，。,\.\s]|$)|我的名字是(.{1,10}?)(?:[，。,\.\s]|$)", "名字"),
        (r"我(?:喜欢|爱吃)(?:吃)?(.{1,10}?)(?:[，。,\.\s]|$)", "喜好"),
        (r"我(?:来自|从)(.{1,10}?)(?:来|过来)?(?:[，。,\.\s]|$)", "来自"),
        (r"我是(?:一[个名位])?(冒险者|战士|法师|弓箭手|盗贼|牧师|商人|旅行者|猎人|骑士|术士|游侠)(?:[，。,\.\s]|$)", "职业"),
        (r"我(?:的|想|要)(?:找?的?)?(?:任务|目标)是(.{1,15}?)(?:[，。,\.\s]|$)", "任务"),
    ]

    def __init__(self, provider=None):
        self.provider = provider

    def extract(self, player_input: str, turn: int) -> KeyMemory | None:
        if self.provider and hasattr(self.provider, 'extract_key_fact'):
            return self._extract_llm(player_input, turn)
        return self._extract_rule(player_input, turn)

    def _extract_rule(self, text: str, turn: int) -> KeyMemory | None:
        for pattern, topic in self.RULE_PATTERNS:
            m = re.search(pattern, text)
            if m:
                content = (m.group(1) or m.group(2) or "").strip()
                if not content or content.isdigit() or len(content) > 15:
                    continue
                return KeyMemory(topic=topic, content=content, turn=turn)
        return None

    def _extract_llm(self, text: str, turn: int) -> KeyMemory | None:
        try:
            result = self.provider.extract_key_fact(text)
            if result and result.get("topic") and result.get("content"):
                return KeyMemory(topic=result["topic"], content=result["content"], turn=turn)
        except Exception:
            return self._extract_rule(text, turn)
        return None


class MemoryStore:
    """持久化存储。每个 NPC 独立文件，用绝对路径避免工作目录问题。"""

    def __init__(self, data_dir: str = ""):
        # 使用绝对路径，避免相对路径随工作目录变化
        if data_dir:
            self.data_dir = data_dir
        else:
            self.data_dir = os.path.join(config.PROJECT_ROOT, "data")
        os.makedirs(self.data_dir, exist_ok=True)

    def _filepath(self, npc_id: str) -> str:
        """每个 NPC 独立文件名：data/{npc_id}_memory.json"""
        safe = re.sub(r'[<>:"/\\|?*]', '_', npc_id)
        return os.path.join(self.data_dir, f"{safe}_memory.json")

    def create_npc(self, name: str, role: str, location: str, *,
                   world_setting: str = "",
                   backstory: str = "", personality: str = "",
                   knowledge: list[str] | None = None) -> NPCMemory:
        return NPCMemory(
            name=name, role=role, location=location,
            world_setting=world_setting,
            backstory=backstory, personality=personality,
            knowledge_base=knowledge or [],
        )

    def save(self, npc: NPCMemory, npc_id: str = "npc") -> None:
        """保存 NPC 记忆到独立文件。"""
        path = self._filepath(npc_id)
        data = {
            "name": npc.name, "role": npc.role, "location": npc.location,
            "world_setting": npc.world_setting,
            "backstory": npc.backstory, "personality": npc.personality,
            "knowledge_base": npc.knowledge_base,
            "conversation_history": [
                {"speaker": t.speaker, "content": t.content, "emotion": t.emotion}
                for t in npc.conversation_history
            ],
            "key_memories": [
                {"topic": m.topic, "content": m.content, "turn": m.turn}
                for m in npc.key_memories
            ],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load(self, npc_id: str) -> NPCMemory | None:
        """加载 NPC 记忆文件，不存在则返回 None。"""
        path = self._filepath(npc_id)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            npc = NPCMemory(
                name=data["name"], role=data["role"], location=data["location"],
                world_setting=data.get("world_setting", ""),
                backstory=data["backstory"], personality=data["personality"],
                knowledge_base=data.get("knowledge_base", []),
            )
            for t in data.get("conversation_history", []):
                npc.add_turn(ConversationTurn(
                    speaker=t["speaker"], content=t["content"], emotion=t.get("emotion", "")))
            for m in data.get("key_memories", []):
                npc.key_memories.append(KeyMemory(
                    topic=m["topic"], content=m["content"], turn=m.get("turn", 0)))
            return npc
        except Exception as e:
            print(f"  ⚠ 加载记忆失败 [{npc_id}]: {e}")
            return None

    def build_context(self, npc: NPCMemory, recent_n: int = 10) -> dict[str, Any]:
        return {
            "name": npc.name, "role": npc.role, "location": npc.location,
            "world_setting": npc.world_setting,
            "backstory": npc.backstory, "personality": npc.personality,
            "knowledge": npc.knowledge_base,
            "key_memory_context": npc.key_memory_context,
            "recent_history": [
                {"speaker": t.speaker, "content": t.content}
                for t in npc.recent_history(recent_n)
            ],
        }
