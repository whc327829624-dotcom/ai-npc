"""
终端交互层 —— 负责格式化输出和人机交互的显示逻辑。
"""

import time

from brain.engine import BrainEngine


class TerminalInterface:
    """
    终端界面 —— 将 BrainEngine 的响应渲染为可读的终端输出。
    分离显示逻辑，方便后续替换为 GUI / Web 前端。
    """

    WIDTH = 70
    DELAY = 0.15  # 默认打字机延迟（秒）

    def __init__(self, brain: BrainEngine):
        self.brain = brain

    def render_welcome(self) -> None:
        """打印游戏开始画面。"""
        npc = self.brain.npc
        mood = self.brain.mood
        self._print_box(
            f"⚔  A I   N P C  交 互 原 型 ⚔\n\n"
            f"地点：{npc.location}\n"
            f"面前站着 {npc.name} —— {npc.role}\n"
            f"API：{self._provider_label()}\n\n"
            f"输入文字与其对话，输入 exit 退出。\n"
            f"注意：{npc.name} 可不是好脾气的人。"
        )

    def render_npc_reply(self, response: dict) -> None:
        """渲染 NPC 的一轮回复。"""
        npc = self.brain.npc
        emotion = response.get('emotion', '')
        print()
        self._typewrite(f"[{npc.name}] [{emotion}]")
        self._typewrite(f"  {response['content']}")
        print()

    def render_mood_bar(self) -> None:
        """渲染心情条 —— 可视化当前 NPC 的情绪状态。"""
        mood = self.brain.mood
        val = mood.value
        tier = mood.tier.name
        label = mood.label

        # 心情条颜色标记
        if val >= 75:
            bar_fill, bar_empty, color = "█", "░", "🟢"
        elif val >= 40:
            bar_fill, bar_empty, color = "▓", "░", "🟡"
        elif val >= 20:
            bar_fill, bar_empty, color = "▒", "░", "🟠"
        else:
            bar_fill, bar_empty, color = " ", "░", "🔴"

        bar_len = 20
        filled = int(val / 100 * bar_len)
        bar = bar_fill * filled + bar_empty * (bar_len - filled)

        print(f"  {color} [心情] {bar} {val:3d}%  {label}")

    def render_memory_panel(self) -> None:
        """渲染关键记忆面板。"""
        memories = self.brain.key_memories
        if not memories:
            return
        lines = []
        for i, m in enumerate(memories, 1):
            lines.append(f"  {i}. [{m.topic}] {m.content}  (第{m.turn}回合)")
        box = "🧠 NPC 的记忆\n\n" + "\n".join(lines)
        self._print_box(box)

    def render_turn_summary(self) -> None:
        """显示当前状态摘要。"""
        npc = self.brain.npc
        memory_count = len(npc.key_memories)
        mem_hint = f" · 记忆 {memory_count}/3" if memory_count else ""
        print(f"  ── 第 {self.brain.turn_count + 1} 回合 · 对话 {len(npc.conversation_history)} 条{mem_hint} ──")
        print()

    def render_goodbye(self) -> None:
        """退出时保存并告别。"""
        self.brain.save_memory()
        npc = self.brain.npc
        mood = self.brain.mood

        # 根据最终心情说不同的话
        if mood.value < 20:
            farewell = "（头也不抬地挥了挥手）赶紧走。下次来之前先想清楚自己要什么。"
        elif mood.value < 50:
            farewell = f"啧，总算走了。下次带点脑子来。"
        else:
            farewell = f"（难得地抬头看了你一眼）下次来记得带点材料。龙血草、月光粉，随便。别空手。"

        print()
        self._typewrite(f"[{npc.name}] {farewell}")
        print()

        # 结束时展示完整状态
        self.render_mood_bar()
        self.render_memory_panel()
        self._print_box("💾 对话记录已保存到 data/npc_memory.json")

    def get_input(self) -> str:
        """获取玩家输入。"""
        return input("\n  🗣 你: ").strip()

    # ── 辅助方法 ──

    def _provider_label(self) -> str:
        """返回可读的 Provider 名称。"""
        p = self.brain.provider
        name = type(p).__name__
        if "Mock" in name:
            return "Mock (模拟)"
        elif "DeepSeek" in name:
            return f"DeepSeek ({p.model})"
        return name

    def _typewrite(self, text: str, delay: float | None = None) -> None:
        """逐字打印，模拟打字机效果。"""
        d = delay if delay is not None else self.DELAY
        for ch in text:
            print(ch, end="", flush=True)
            if ch not in {" ", "\n"}:
                time.sleep(d / 30)
        print()

    def _print_box(self, text: str) -> None:
        """在边框内打印文字。"""
        print()
        print("╔" + "═" * self.WIDTH + "╗")
        for line in text.split("\n"):
            display_len = sum(
                2 if '\u4e00' <= c <= '\u9fff' or '\u3000' <= c <= '\u303f' or '\uff00' <= c <= '\uffef'
                else 1 for c in line
            )
            pad = max(0, self.WIDTH - display_len - 1)
            padded = f"║ {line}{' ' * pad}║"
            print(padded)
        print("╚" + "═" * self.WIDTH + "╝")
