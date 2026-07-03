"""
AI NPC 交互原型 —— 入口文件。

NPC 模板现在存储在 npc_templates/ 目录下的独立 JSON 文件中。
添加新角色只需创建一个 JSON 文件，无需改代码。

用法:
    python main.py                              # 默认 NPC（炼金术士 莫里斯）
    python main.py --npc grotto_witch            # 沼泽女巫
    python main.py --npc spymaster               # 情报贩子
    python main.py --npc my_custom_npc           # 你自己添加的 NPC
    python main.py --list                        # 列出所有可用的 NPC
    python main.py --mock                        # 切回 Mock 模式（不烧 API 额度）
    python main.py --deepseek --key sk-xxx       # DeepSeek + 指定 Key
"""

import argparse
import json
import os
import sys
from pathlib import Path

import config
from memory.store import MemoryStore
from brain.api import create_provider
from brain.engine import BrainEngine
from brain.mood import MoodEngine
from interface.terminal import TerminalInterface
from interface.game_loop import GameLoop


# ═══════════════════════════════════════════════════════════════
# NPC 模板加载器 —— 从 JSON 文件读取
# ═══════════════════════════════════════════════════════════════

TEMPLATES_DIR = Path(__file__).parent / "npc_templates"


def load_all_templates() -> dict[str, dict]:
    """扫描 npc_templates/ 目录，加载所有 .json 文件。"""
    templates = {}
    if not TEMPLATES_DIR.exists():
        print(f"\n  ⚠ 模板目录不存在: {TEMPLATES_DIR}")
        print("    已自动创建，请将 NPC JSON 文件放入其中。")
        TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
        return templates

    for f in TEMPLATES_DIR.glob("*.json"):
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
            npc_id = data.get("id", f.stem)
            templates[npc_id] = data
        except json.JSONDecodeError as e:
            print(f"  ⚠ 模板文件格式错误: {f.name} → {e}")
        except Exception as e:
            print(f"  ⚠ 无法加载模板: {f.name} → {e}")

    return templates


def list_templates(templates: dict[str, dict]) -> None:
    """打印所有 NPC 模板的摘要信息（给 --list 用）。"""
    print()
    print("╔" + "═" * 65 + "╗")
    print("║  📜 可用的 NPC 模板" + " " * 45 + "║")
    print("╠" + "═" * 65 + "╣")
    for npc_id, t in templates.items():
        name = t.get("name", "???")
        role = t.get("role", "???")
        location = t.get("location", "???")
        print(f"║  {name}  ({npc_id})")
        print(f"║    {role} · {location}")
        print("║" + " " * 65 + "║")
    print("╚" + "═" * 65 + "╝")
    print()
    print("  添加新 NPC：把 JSON 文件放入 npc_templates/ 目录即可。")
    print("  启动新 NPC：python main.py --npc <文件名不含.json>")
    print()


def build_npc(template: dict, provider_type: str = "", npc_id: str = "") -> BrainEngine:
    """
    从一个模板字典构建完整的 BrainEngine。
    模板字典来自 JSON 文件，包含 name/role/location/backstory/personality/knowledge 等字段。
    """
    store = MemoryStore()
    npc = store.create_npc(
        name=template["name"],
        role=template["role"],
        location=template["location"],
        backstory=template["backstory"],
        personality=template["personality"],
        world_setting=template.get("world_setting", ""),
        knowledge=template.get("knowledge", []),
    )

    # 如果模板提供了自定义心情参数，用模板覆盖全局配置
    mood_profile = template.get("mood_profile", {})
    mood_initial = template.get("initial_mood", config.MOOD_INITIAL)
    mood = MoodEngine(initial_mood=mood_initial)

    # 将心情阈值存到 mood 实例上（供 Prompt 构建时使用）
    if mood_profile:
        mood.custom_profile = mood_profile

    provider = create_provider(provider_type or config.API_TYPE)
    return BrainEngine(npc=npc, provider=provider, memory_store=store, mood=mood, npc_id=npc_id)


def main():
    # ── 加载所有模板 ──
    templates = load_all_templates()

    parser = argparse.ArgumentParser(
        description="AI NPC 交互原型 — 游戏角色 × 心情状态机 × JSON 模板",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py --list                    # 列出所有可用的 NPC
  python main.py                           # 默认：炼金术士莫里斯
  python main.py --npc grotto_witch         # 沼泽女巫
  python main.py --npc my_character         # 你自己在 npc_templates/ 中添加的角色
  python main.py --mock                     # Mock 模式（离线调试）
        """,
    )
    parser.add_argument("--list", action="store_true",
                        help="列出所有可用的 NPC 模板，然后退出")
    parser.add_argument("--mock", action="store_true",
                        help="使用模拟 API（不消耗 API 额度）")
    parser.add_argument("--deepseek", action="store_true",
                        help="使用 DeepSeek API（默认）")
    parser.add_argument("--key", type=str, default="",
                        help="DeepSeek API Key")
    parser.add_argument("--model", type=str, default="",
                        help="模型名")
    parser.add_argument("--npc", type=str, default="alchemist",
                        help="NPC 模板名（对应 npc_templates/ 下的文件名，不含 .json）")
    args = parser.parse_args()

    # ── --list: 展示所有模板后退出 ──
    if args.list:
        list_templates(templates)
        return

    # ── 确定 API 模式 ──
    provider_type = config.API_TYPE  # 默认从 config 读取
    provider_kwargs = {}

    if args.mock:
        provider_type = "mock"
    elif args.deepseek:
        provider_type = "deepseek"
        if args.key:
            provider_kwargs["api_key"] = args.key
        if args.model:
            provider_kwargs["model"] = args.model

    # ── DeepSeek Key 检查 ──
    if provider_type == "deepseek":
        effective_key = args.key or config.DEEPSEEK_API_KEY
        if not effective_key:
            print("\n  ⚠ DeepSeek API 需要 Key。")
            print("    方式 1: 在 config.py 中设置 DEEPSEEK_API_KEY")
            print("    方式 2: python main.py --deepseek --key sk-xxx\n")
            print("    已自动回退到 Mock 模式。\n")
            provider_type = "mock"

    # ── 查找 NPC 模板 ──
    template = templates.get(args.npc)
    if template is None:
        print(f"\n  ⚠ 找不到 NPC 模板: '{args.npc}'")
        print(f"    可用模板: {', '.join(templates.keys()) or '(无)'}")
        print(f"    把 JSON 文件放入 npc_templates/ 目录即可添加新角色。")
        print(f"    运行 python main.py --list 查看所有可用 NPC。\n")
        sys.exit(1)

    # ── 构建并启动 ──
    brain = build_npc(template, provider_type, npc_id=args.npc)

    terminal = TerminalInterface(brain)
    loop = GameLoop(terminal, brain)
    loop.run()


if __name__ == "__main__":
    main()
