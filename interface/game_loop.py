"""
游戏主循环 —— 连接 TerminalInterface 与 BrainEngine。
"""

import config
from interface.terminal import TerminalInterface
from brain.engine import BrainEngine


class GameLoop:
    """游戏主循环。read → evaluate → think → render。"""

    def __init__(self, terminal: TerminalInterface, brain: BrainEngine):
        self.terminal = terminal
        self.brain = brain
        self._running = False

    def run(self) -> None:
        """启动主循环。"""
        self._running = True
        self.terminal.render_welcome()

        # 首回合先展示初始心情
        self.terminal.render_mood_bar()
        print()

        for turn in range(1, config.MAX_TURNS + 1):
            if not self._running:
                break

            # 1. 回合摘要
            self.terminal.render_turn_summary()

            # 2. 读取玩家输入
            player_input = self.terminal.get_input()

            # 3. 检查退出
            if self._is_exit(player_input):
                self.terminal.render_goodbye()
                self._running = False
                break

            if not player_input:
                continue

            # 4. Brain 处理 → 内部已完成 心情评估 + 记忆提取 + LLM 调用 + 存档
            try:
                response = self.brain.think(player_input)
            except Exception as e:
                print(f"\n  ⚠ 处理出错: {e}")
                continue

            # 5. 渲染 NPC 回复
            self.terminal.render_npc_reply(response)

            # 6. 渲染心情条（每次回复后更新）
            self.terminal.render_mood_bar()

        # 循环结束时自动保存
        if turn >= config.MAX_TURNS:
            self.brain.save_memory()
            print(f"\n  📋 已达到最大回合数 ({config.MAX_TURNS})，对话自动保存。")

    def _is_exit(self, text: str) -> bool:
        return text.lower() in config.EXIT_COMMANDS
