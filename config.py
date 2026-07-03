"""
配置模块 —— 所有常量集中管理，方便调试与扩展。
"""

import os
import secrets

# 项目根目录
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

# 游戏循环设置
MAX_TURNS = 50          # 最大回合数
EXIT_COMMANDS = {"exit", "quit", "q"}

# ── JWT 认证配置 ──
JWT_SECRET = os.environ.get("JWT_SECRET", secrets.token_hex(32))
JWT_EXPIRATION_SECONDS = 7 * 24 * 3600  # 7 天

# ── NPC 默认属性 ──
DEFAULT_NPC_NAME = "莫里斯"
DEFAULT_NPC_ROLE = "炼金术士"
DEFAULT_LOCATION = "翡翠镇·瓶中之雾炼金工坊"

# ── API 配置 ──
API_TYPE = "deepseek"   # "mock" / "deepseek" / "claude" / "openai"

# DeepSeek API 配置
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")

# API 通用参数
API_MAX_TOKENS = 256
API_TEMPERATURE = 0.7

# ── 记忆系统配置 ──
MAX_KEY_MEMORIES = 3        # 最多记住的玩家关键信息条数
MEMORY_CONTEXT_HISTORY = 10 # 每次拼入 System Prompt 的最近对话条数

# ── 心情系统配置 ──
MOOD_INITIAL = 60           # 初始心情值 (0-100)
MOOD_MAX = 100
MOOD_MIN = 0

MOOD_DECAY_PER_TURN = 3     # 每回合自然衰减（不喜欢被打扰）
MOOD_BUMP_NEUTRAL = 0       # 中性输入不回弹（不是加分项）
MOOD_BUMP_POSITIVE = 8      # 正面输入的额外回弹
MOOD_PENALTY_NEGATIVE = 15  # 负面输入的惩罚

MOOD_RECOVER_PER_TURN = 0   # 低心情无自然恢复（需要正面输入）

# 心情分档与对应的语音标签
MOOD_THRESHOLD_CHEERFUL = 75
MOOD_THRESHOLD_NEUTRAL = 40
MOOD_THRESHOLD_IRRITATED = 20

# 负面词表 —— 用于规则模式的心情分析
NEGATIVE_WORDS = {
    "傻逼", "傻", "笨", "蠢", "滚", "垃圾", "废物", "闭嘴", "讨厌",
    "无聊", "烦", "恶心", "烂", "差劲", "混蛋", "白痴",
    "有病", "弱智", "去死", "滚开", "废话", "骗子", "坑",
    "气死", "菜鸟", "low", "sb", "fuck", "shit",
}

# 正面词表 —— 用于规则模式的心情分析
POSITIVE_WORDS = {
    "谢谢", "感谢", "厉害", "聪明", "棒", "赞", "好",
    "佩服", "了不起", "帅", "酷", "漂亮", "优秀",
    "喜欢", "有趣", "崇拜", "大师", "专家", "天才",
    "nice", "good", "great", "cool", "awesome",
    "对不起", "抱歉", "请教", "请问",
}
