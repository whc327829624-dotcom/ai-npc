"""
API 适配层 —— 统一接口，支持 Mock / DeepSeek / Claude。
通过工厂函数 create_provider() 按 config.API_TYPE 自动选择。
"""

from abc import ABC, abstractmethod
from typing import Any
import json
import re
import traceback

import config


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, context: dict[str, Any], player_input: str) -> dict[str, Any]:
        ...


def build_system_prompt(context: dict[str, Any]) -> str:
    npc_name = context.get("name", "")
    npc_role = context.get("role", "")
    location = context.get("location", "")
    world_setting = context.get("world_setting", "")
    backstory = context.get("backstory", "")
    personality = context.get("personality", "")
    knowledge = context.get("knowledge", [])
    key_memories = context.get("key_memory_context", "")
    mood = context.get("mood_snapshot", {})

    parts = [f"【角色】你是 {npc_name}，{location} 的 {npc_role}。"]

    if world_setting:
        parts.append("")
        parts.append(f"【世界观】{world_setting}")

    parts += [
        "", f"【背景】{backstory}", "", f"【性格】{personality}",
        "", "【你对这个世界的了解】",
    ]
    for k in knowledge:
        parts.append(f"  . {k}")

    if mood and mood.get("tone_modifier"):
        parts.append("")
        parts.append("【当前心情】")
        parts.append(mood["tone_modifier"])

    if key_memories:
        parts.append("")
        parts.append(key_memories)
        parts.append("请在对话中自然地体现出你已经知道这些信息。")

    parts.append("")
    parts.append("【行为规则】")
    parts.append("1. 你是游戏角色，不是客服。不要用客服话术。")
    parts.append("2. 第一人称扮演，可用口语词（啧、哼、切）。")
    parts.append("3. 心情差就表现出来，心情好也无需隐藏。")
    parts.append("4. 200字以内。")
    parts.append("5. 末尾用 [emotion:xxx] 标注情绪。")
    parts.append("6. 主动推进剧情，提供线索。")
    return "\n".join(parts)


def _parse_emotion(raw: str) -> tuple[str, str, str]:
    """
    从 LLM 返回的 raw 文本中拆出正文、情绪标签、内心思考。
    返回 (content, emotion_label, internal_thought)
    """
    emotion = ""
    content = raw
    it = ""

    # 匹配 [emotion:xxx]  —— 注意是单反斜杠转义 [
    m = re.search(r'\[emotion:(.+?)\]', raw)
    if m:
        emotion = m.group(1).strip()
        content = raw[:m.start()].strip()

    m2 = re.search(r'\[思考:(.+?)\]', raw, re.DOTALL)
    if m2:
        it = m2.group(1).strip()

    return content, emotion, it


# ═══════════════════════════════════════════════════════
# MockProvider
# ═══════════════════════════════════════════════════════

class MockProvider(LLMProvider):
    def generate(self, context: dict[str, Any], player_input: str) -> dict[str, Any]:
        npc_name = context.get("name", "NPC")
        npc_role = context.get("role", "村民")
        location = context.get("location", "未知地点")
        mood = context.get("mood_snapshot", {})
        mood_tier = mood.get("tier", "NEUTRAL")

        mood_prefixes = {
            "CHEERFUL": "（露出一个难得的似笑非笑的表情）",
            "NEUTRAL": "",
            "GRUMPY": "（啧了一声）",
            "IRRITATED": "（把试管砸在桌上）",
        }
        prefix = mood_prefixes.get(mood_tier, "")

        tier_map = {
            "CHEERFUL": {"你好": f"哦？有客人。{npc_name}。什么事？"},
            "NEUTRAL": {"你好": f"嗯。{npc_name}。{npc_role}。说正事。"},
            "GRUMPY": {"你好": f"啧。再来一个。{npc_name}。有话说。"},
            "IRRITATED": {"你好": f"我没空。三秒说不清楚就滚出去。"},
        }.get(mood_tier, {})

        content = ""
        for kw, reply in tier_map.items():
            if kw in player_input:
                content = reply
                break
        if not content:
            content = self._generic_reply(player_input, npc_name, npc_role, mood_tier)
        if prefix and prefix not in content:
            content = prefix + content

        return {
            "content": content,
            "emotion": {"CHEERFUL":"略微愉悦","NEUTRAL":"平淡","GRUMPY":"不耐烦","IRRITATED":"暴躁"}.get(mood_tier, "平淡"),
            "internal_thought": f"[{npc_name}] ...",
        }

    def _generic_reply(self, pi, name, role, tier):
        import random
        replies = {
            "CHEERFUL": [f"({name}挑起眉) 有意思。继续说。"],
            "NEUTRAL": [f"({name}瞥了一眼) 说重点。"],
            "GRUMPY": [f"({name}敲桌子) 啧。说重点。"],
            "IRRITATED": [f"({name}怒) 你到底想干什么？"],
        }
        return random.choice(replies.get(tier, replies["NEUTRAL"]))


# ═══════════════════════════════════════════════════════
# DeepSeekProvider
# ═══════════════════════════════════════════════════════

class DeepSeekProvider(LLMProvider):
    def __init__(self, api_key="", model="", base_url=""):
        self.api_key = api_key or config.DEEPSEEK_API_KEY
        self.model = model or config.DEEPSEEK_MODEL
        self.base_url = base_url or config.DEEPSEEK_BASE_URL
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    def generate(self, context, player_input):
        system_prompt = build_system_prompt(context)
        mood = context.get("mood_snapshot", {})
        print(f"  [Flow] System Prompt ({len(system_prompt)} chars) mood={mood.get('tier','?')}")

        messages = [{"role": "system", "content": system_prompt}]
        for turn in context.get("recent_history", []):
            role = "user" if turn.get("speaker") == "player" else "assistant"
            messages.append({"role": role, "content": turn["content"]})
        messages.append({"role": "user", "content": player_input})

        print(f"  [Flow] Calling DeepSeek ({self.model})...")
        try:
            resp = self.client.chat.completions.create(
                model=self.model, messages=messages,
                max_tokens=config.API_MAX_TOKENS, temperature=config.API_TEMPERATURE,
            )
            raw = resp.choices[0].message.content or ""
            print(f"  [Flow] Response ({len(raw)} chars)")
        except Exception as e:
            # 网络超时、API 限流、Key 失效等 —— 优雅降级
            print(f"  [Flow] API ERROR: {e}")
            traceback.print_exc()
            raw = self._fallback_reply(context, player_input, str(e))

        content, emotion, it = _parse_emotion(raw)
        return {"content": content, "emotion": emotion or "中性", "internal_thought": it}

    def _fallback_reply(self, context, player_input, error_msg):
        """
        API 调用失败时的降级回复 —— 用规则生成一句话，
        让 NPC 假装"走神了"而不是直接崩掉。
        """
        name = context.get("name", "NPC")
        mood = context.get("mood_snapshot", {})
        tier = mood.get("tier", "NEUTRAL")
        fallbacks = {
            "CHEERFUL": f"（{name}揉了揉太阳穴）抱歉，刚才好像走了个神。你说什么来着？",
            "NEUTRAL": f"（{name}愣了一下）……嗯？再说一遍？",
            "GRUMPY": f"（{name}不耐烦地敲了敲桌子）啧，没听清。",
            "IRRITATED": f"（{name}怒视着你）我现在没心情听废话。",
        }
        return fallbacks.get(tier, fallbacks["NEUTRAL"])

    def extract_key_fact(self, player_input):
        """
        使用 LLM 从玩家输入中提取关键个人信息。
        失败时静默返回 None（不影响主流程）。
        """
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是信息提取器。只返回JSON。"},
                    {"role": "user", "content": (
                        "从玩家发言提取个人信息。有则返回{\"topic\":\"类别\",\"content\":\"内容\"}，"
                        "无则返回{\"topic\":null,\"content\":null}。类别:名字/喜好/来自/职业/任务/其他。\n"
                        f"玩家: {player_input}"
                    )},
                ],
                max_tokens=80, temperature=0.1, response_format={"type": "json_object"},
            )
            result = json.loads(resp.choices[0].message.content or "")
            if result.get("topic") and result.get("content"):
                return {"topic": result["topic"], "content": result["content"]}
        except Exception:
            pass
        return None


# ═══════════════════════════════════════════════════════
# ClaudeProvider
# ═══════════════════════════════════════════════════════

class ClaudeProvider(LLMProvider):
    def __init__(self, **kw):
        self.model = kw.get("model", "claude-sonnet-5")
        self.api_key = kw.get("api_key", config.DEEPSEEK_API_KEY)

    def generate(self, context, player_input):
        """
        Claude 走 Anthropic SDK。如果 SDK 不可用则优雅降级到 fallback。
        """
        system_prompt = build_system_prompt(context)
        messages = []
        for turn in context.get("recent_history", []):
            role = "user" if turn.get("speaker") == "player" else "assistant"
            messages.append({"role": role, "content": turn["content"]})
        messages.append({"role": "user", "content": player_input})

        try:
            import anthropic
            client = anthropic.Anthropic(api_key=self.api_key)
            resp = client.messages.create(
                model=self.model,
                max_tokens=config.API_MAX_TOKENS,
                system=system_prompt,
                messages=messages,
            )
            raw = resp.content[0].text
        except ImportError:
            raw = f"（需要安装 anthropic SDK: pip install anthropic）\n[emotion:系统]"
        except Exception as e:
            print(f"  [Flow] Claude API ERROR: {e}")
            name = context.get("name", "NPC")
            raw = f"（{name}皱起眉头，似乎在思考什么）……\n[emotion:疑惑]"

        content, emotion, it = _parse_emotion(raw)
        return {"content": content, "emotion": emotion or "中性", "internal_thought": it}


# ═══════════════════════════════════════════════════════
# 工厂函数
# ═══════════════════════════════════════════════════════

def create_provider(provider_type="", **kwargs):
    pt = provider_type or config.API_TYPE
    if pt == "mock":
        return MockProvider()
    elif pt == "deepseek":
        return DeepSeekProvider(**kwargs)
    elif pt == "claude":
        return ClaudeProvider(**kwargs)
    else:
        raise ValueError(f"Unknown API type: {pt}")
