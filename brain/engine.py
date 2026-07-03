"""
逻辑处理层 —— NPC 的"大脑"。
连接 Memory、API Provider、KeyMemoryExtractor、MoodEngine，
对外暴露 think() 方法。

完整请求处理流程（每一步都有日志输出）:

  ┌─────────────┐
  │ Interface   │  玩家输入 "我叫李明，你是傻逼吗"
  └──────┬──────┘
         │ player_input
         ▼
  ┌─────────────┐
  │ Brain.think │
  └──────┬──────┘
         │
    ┌────▼───────────────────────────────────────────────┐
    │  Step 0: 心情评估                                   │
    │  MoodEngine.evaluate(player_input)                  │
    │  → 分析情感 → 计算Δ → 更新心情值 → 返回 MoodSnapshot │
    │  → snapshot.tone_modifier 注入 System Prompt         │
    ├────────────────────────────────────────────────────┤
    │  Step 1: 提取关键记忆                                │
    │  KeyMemoryExtractor.extract(player_input)            │
    ├────────────────────────────────────────────────────┤
    │  Step 2: 构建上下文（含关键记忆 + 心情）              │
    │  MemoryStore.build_context(npc)                      │
    │  + mood_snapshot                                    │
    ├────────────────────────────────────────────────────┤
    │  Step 3: 调用 LLM                                    │
    │  provider.generate(context, player_input)            │
    │  → System Prompt 包含: 角色人设 + 心情语气 + 记忆     │
    ├────────────────────────────────────────────────────┤
    │  Step 4: 写入对话历史                                 │
    └────────────────────────────────────────────────────┘
"""

from typing import Any

import config
from .api import LLMProvider, create_provider
from .mood import MoodEngine, MoodSnapshot
from memory.store import (
    MemoryStore,
    NPCMemory,
    ConversationTurn,
    KeyMemory,
    KeyMemoryExtractor,
)


class BrainEngine:
    """
    Brain 引擎 —— NPC 的"大脑"。
    五大组件协同工作：MemoryStore / NPCMemory / LLMProvider / KeyMemoryExtractor / MoodEngine
    """

    def __init__(
        self,
        npc: NPCMemory,
        provider: LLMProvider | None = None,
        memory_store: MemoryStore | None = None,
        extractor: KeyMemoryExtractor | None = None,
        mood: MoodEngine | None = None,
        npc_id: str = "",
    ):
        self.npc = npc
        self.provider = provider or create_provider("mock")
        self.memory_store = memory_store or MemoryStore()
        self.mood = mood or MoodEngine(initial_mood=config.MOOD_INITIAL)
        self.npc_id = npc_id  # 用于按 NPC 独立持久化

        # 关键记忆提取器
        use_llm = isinstance(self.provider, type(create_provider("deepseek")))
        actual_provider = self.provider if use_llm else None
        self.extractor = extractor or KeyMemoryExtractor(provider=actual_provider)

    # ── 核心方法 ──

    def think(self, player_input: str) -> dict[str, Any]:
        """
        处理玩家输入，返回 NPC 的回复。

        流程概览:
          Step 0: 心情评估 → 更新 MoodEngine
          Step 1: 提取关键记忆 → 存入 npc.key_memories
          Step 2: 构建完整上下文（含心情语气 + 关键记忆）
          Step 3: 调用 LLM Provider 生成回复
          Step 4: 将本回合对话写入历史
        """
        turn = self.turn_count + 1

        # ═══════════════════════════════════════════════════
        # Step 0: 心情评估 —— 玩家的话是好是坏？
        # ═══════════════════════════════════════════════════
        snapshot = self.mood.evaluate(player_input)
        print(f"  💟 [Step 0] 心情评估 — {snapshot.label} ({snapshot.value}/100)")
        print(f"           {self.mood.last_change_reason}")

        # ═══════════════════════════════════════════════════
        # Step 1: 提取关键记忆
        # ═══════════════════════════════════════════════════
        memory = self.extractor.extract(player_input, turn)
        if memory:
            self.npc.add_key_memory(memory)
            print(f"  🧠 [Step 1] 记住关键信息: [{memory.topic}] {memory.content}")
        else:
            print(f"  🔍 [Step 1] 未从输入中提取到关键信息")

        # ═══════════════════════════════════════════════════
        # Step 2: 构建上下文（含心情语气 + 关键记忆）
        # ═══════════════════════════════════════════════════
        context = self.memory_store.build_context(
            self.npc, recent_n=config.MEMORY_CONTEXT_HISTORY
        )
        # 注入心情快照
        context["mood_snapshot"] = {
            "value": snapshot.value,
            "tier": snapshot.tier.name,
            "label": snapshot.label,
            "tone_modifier": snapshot.tone_modifier,
        }
        print(f"  📝 [Step 2] 上下文已构建 (tier={snapshot.tier.name}, memories={len(self.npc.key_memories)})")

        # ═══════════════════════════════════════════════════
        # Step 3: 调用 LLM
        # ═══════════════════════════════════════════════════
        response = self.provider.generate(context, player_input)

        # ═══════════════════════════════════════════════════
        # Step 4: 写入对话历史
        # ═══════════════════════════════════════════════════
        self.npc.add_turn(ConversationTurn(
            speaker="player",
            content=player_input,
        ))
        self.npc.add_turn(ConversationTurn(
            speaker="npc",
            content=response["content"],
            emotion=response.get("emotion", ""),
        ))
        print(f"  💾 [Step 4] 对话已存档 (总 {len(self.npc.conversation_history)} 条)")

        return response

    def save_memory(self) -> None:
        """持久化当前 NPC 的全部记忆到独立文件。"""
        self.memory_store.save(self.npc, self.npc_id or "npc")

    # ── 属性 ──

    @property
    def turn_count(self) -> int:
        return len(self.npc.conversation_history) // 2

    @property
    def key_memories(self) -> list[KeyMemory]:
        return self.npc.key_memories
