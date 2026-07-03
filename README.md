# ⚔️ RoleForge — AI NPC 交互系统

> 角色扮演对话引擎 · 让 NPC 真正"活"起来

**RoleForge** 是一个 AI 驱动的 NPC 对话系统。玩家可以与多个游戏角色进行沉浸式对话，每个 NPC 拥有独立的性格背景、心情状态机、记忆系统和语气变化。支持多 LLM 后端热切换，NPC 模板热插拔，Docker 一键部署。

🔗 **在线演示**: http://47.94.11.27:8080 （打开即用）

---

## 🎯 核心特性

| 特性 | 说明 |
|---|---|
| 🧠 **多 LLM 适配** | DeepSeek / Claude / Mock 三种 Provider，工厂模式一键切换 |
| 💟 **心情状态机** | 独立于 LLM 的规则引擎，4 档心情 (CHEERFUL → IRRITATED)，连续攻击惩罚递增 |
| 🧩 **关键记忆提取** | 规则 + LLM 双重提取，自动记住玩家名字/喜好/来历 |
| 🎭 **四档语气切换** | 每个 NPC 四套对话风格，随心情自动切换 |
| 🔌 **NPC 热插拔** | 在 `npc_templates/` 丢一个 JSON 文件即可添加新角色，无需改代码 |
| 🌐 **Web 端 + 终端** | Flask SPA 前端 + 终端打字机界面，两套入口 |
| 💾 **双写持久化** | SQLite + JSON 文件，会话关闭后数据不丢失 |
| 🐳 **Docker 部署** | 一行命令上线，数据卷挂载 |
| ✅ **25 个测试** | pytest 覆盖心情/记忆/聊天 API，Mock 模式零成本跑通 |

---

## 📸 界面预览

```
╔══════════ Web 端 ══════════╗  ╔══════════ 终端版 ═══════════╗
║ 左侧 NPC 列表 + 心情条      ║  ║ 🟡 [心情] ████░░ 60% 还行吧 ║
║ 右侧对话区 + 打字指示器      ║  ║ [莫里斯] [略微愉悦]         ║
║ 模板编辑器 (CRUD)           ║  ║   哦？有客人。什么事？       ║
╚════════════════════════════╝  ╚═══════════════════════════════╝
```

---

## 🏗️ 技术栈

| 层 | 技术 |
|---|---|
| Web 框架 | Flask + flask-cors |
| 数据库 | SQLite (WAL 模式，线程安全) |
| AI 模型 | DeepSeek V3 / Claude (Anthropic SDK) / Mock |
| 前端 | 原生 HTML/CSS/JS (零依赖 SPA) |
| 部署 | Docker + Docker Compose |
| 测试 | pytest (25 个用例) |

---

## 📁 项目结构

```
├── brain/                    # NPC 大脑 —— 核心智能层
│   ├── api.py                #   LLM Provider 适配层（工厂模式）
│   ├── engine.py             #   思考引擎：心情→记忆→上下文→LLM→存档
│   └── mood.py               #   心情状态机（规则驱动，4 档阈值）
├── memory/                   # 记忆模块
│   └── store.py              #   数据结构 + 关键记忆提取器 + JSON 持久化
├── db/                       # 数据库模块
│   └── database.py           #   SQLite 数据访问层（线程安全）
├── interface/                # 交互界面
│   ├── terminal.py           #   终端打字机渲染
│   └── game_loop.py          #   游戏主循环
├── npc_templates/            # NPC JSON 模板（热插拔）
│   ├── alchemist.json        #   炼金术士 莫里斯
│   ├── spymaster.json        #   情报贩子 老鼠·维克
│   └── grotto_witch.json     #   沼泽女巫 苔丝
├── tests/                    # pytest 测试
│   ├── test_mood.py          #   心情状态机测试（8 个）
│   ├── test_memory.py        #   记忆系统测试（10 个）
│   └── test_chat.py          #   聊天 API 测试（7 个）
├── server.py                 # Web 服务入口（Flask）
├── main.py                   # 终端版入口
├── config.py                 # 全局配置集中管理
├── index.html                # 前端 SPA（内联 CSS/JS）
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## 🚀 快速开始

### 本地运行

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动 Web 服务 (默认 5000 端口)
python server.py
# → 浏览器打开 http://localhost:5000

# 3. 或启动终端版
python main.py
python main.py --npc spymaster     # 切换 NPC
python main.py --list              # 列出所有可用 NPC
python main.py --mock              # Mock 模式（离线，不烧 API 额度）

# 4. 运行测试
pytest tests/ -v
```

### Docker 部署

```bash
# 设置 API Key 并启动
DEEPSEEK_API_KEY=sk-xxx docker compose up -d

# 访问 http://localhost:8080
```

---

## 📡 API 文档

### NPC 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/npcs` | 获取所有 NPC 列表 |
| GET | `/api/npcs/{id}` | 获取 NPC 模板详情 |
| GET | `/api/npcs/{id}/full?session=xxx` | 获取 NPC 完整状态（含对话历史） |

### 聊天端点

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/chat` | 发送消息 → `{npc_id, message, session}` |
| POST | `/api/chat/reset` | 重置对话 → `{npc_id, session}` |

### 模板 CRUD

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/templates` | 列出所有模板 |
| POST | `/api/templates` | 创建新模板 |
| PUT | `/api/templates/{id}` | 更新模板 |
| DELETE | `/api/templates/{id}` | 删除模板 |
| POST | `/api/templates/{id}/duplicate` | 复制模板 |

---

## 🧠 架构设计

### 请求处理流程

```
玩家输入
  │
  ├─ Step 0: MoodEngine.evaluate()
  │   关键词匹配 → 计算Δ → 更新心情值
  │   返回 MoodSnapshot（含 tone_modifier）
  │
  ├─ Step 1: KeyMemoryExtractor.extract()
  │   规则正则（首选） + LLM 提取（兜底）
  │   记住名字/喜好/来自/职业/任务
  │
  ├─ Step 2: MemoryStore.build_context()
  │   拼装 System Prompt：
  │   人设 + 世界观 + 知识库 + 关键记忆 + 心情语气
  │
  ├─ Step 3: LLMProvider.generate()
  │   调用 AI 生成回复 + 情绪标签
  │   失败时优雅降级到 fallback 回复
  │
  └─ Step 4: 双写持久化
      SQLite conversation_turns + JSON npc_memory
```

### 心情状态机

完全独立于 LLM，规则引擎驱动：

| 档位 | 阈值 | 效果 |
|---|---|---|
| 😏 CHEERFUL | >75 | 语气轻松，偶尔冷笑话 |
| 😐 NEUTRAL | 40-75 | 正常风格 |
| 😤 GRUMPY | 20-40 | 啧声不断，不耐烦 |
| 🤬 IRRITATED | <20 | 句句带刺，随时爆炸 |

**连续攻击惩罚**：每次辱骂的惩罚 = 基础惩罚 × (1 + 0.5 × (连续次数-1))，越骂越炸。

### LLM Provider 适配

```python
# 工厂模式 —— config.py 改一行即可切换
API_TYPE = "deepseek"   # DeepSeek
API_TYPE = "claude"     # Claude (Anthropic SDK)
API_TYPE = "mock"       # 离线测试，零成本
```

API 调用失败自动降级到 fallback 回复（NPC 假装"走神了"），不会白屏报错。

### 记忆系统

双重提取，最多 3 条，FIFO 淘汰：

1. **规则模式**（无 API 依赖）：正则匹配"我叫xxx""我来自xxx""我喜欢xxx"
2. **LLM 模式**（DeepSeek 可用时）：用 AI 提取复杂个人信息，失败回退到规则

---

## 🎭 添加新 NPC

在 `npc_templates/` 下创建 JSON 文件即可，**无需改任何代码**，服务器自动热加载。

```json
{
  "id": "wandering_knight",
  "name": "流浪骑士",
  "role": "流浪骑士",
  "location": "翡翠镇·老橡树酒馆",
  "backstory": "曾是北方王国的皇家骑士，在战场上失去了一切后开始流浪。左手铠甲下藏着一封从未寄出的信。",
  "personality": "沉默寡言但重情重义，对弱者有天然的守护欲。喝酒的时候话会变多，但从不谈论过去。",
  "appearance": "高大的身影，破旧的铠甲上布满刀痕。右眼角有一道延伸到下巴的伤疤。",
  "initial_mood": 55,
  "mood_profile": {
    "decay_per_turn": 2,
    "bump_positive": 10,
    "penalty_negative": 12,
    "threshold_cheerful": 75,
    "threshold_neutral": 40,
    "threshold_irritated": 20
  },
  "knowledge": [
    "北方王国的军事部署与要塞分布",
    "龙脊山脉三条通往王都的秘密小径",
    "老橡树酒馆的麦酒掺了水——但他不在乎",
    "最近山里出现了不该出现在这个季节的足迹"
  ],
  "speech_style": {
    "good_mood": "话稍多，语气温和，偶尔露出难得的笑容。会用敬语称呼对方",
    "normal": "简洁有力，一两个字回答。保持骑士的礼仪但保持距离",
    "bad_mood": "开始用「你这家伙」代替敬语，手指下意识敲剑柄",
    "furious": "沉声威胁，每个字都像刀刃。不需要喊——冷到极点比怒火更可怕"
  }
}
```

---

## 🧪 测试

```bash
pytest tests/ -v
# ====================== 25 passed ======================
#
# test_mood.py    (8):  心情状态机 —— 初始值/正面提升/负面降低/连续惩罚/阈值切换/Snapshot/边界
# test_memory.py  (10): 记忆系统 —— 规则提取 ×5 + NPCMemory ×3 + MemoryStore ×2
# test_chat.py    (7):  聊天 API —— 发送回复/心情返回/回合递增/历史记录/重置/空消息/不存在NPC
```

所有测试使用 Mock Provider，**不需要任何 API Key** 即可跑通。

---

## 🔮 面试可聊的扩展方向

这些没做但值得在面试中讨论，展示你对系统的理解深度：

| 方向 | 思路 |
|---|---|
| **并发扩展** | Flask → FastAPI 异步 / Gunicorn + gevent worker |
| **流式输出 SSE** | 逐字返回，减少等待感，提升沉浸体验 |
| **向量记忆检索** | 用 Embedding 替代规则提取，支持百轮长期记忆 |
| **WebSocket 实时** | 多人同时与同一个 NPC 对话，NPC 对所有人保持一致 |
| **Prompt 注入防御** | 输入过滤 + System Prompt 加固 + 角色绑定约束 |
| **RAG 知识库** | 把 world_setting 和 knowledge 向量化，检索增强生成 |
| **多 NPC 互动** | NPC 之间也可以对话，玩家旁观或插话 |
| **语音合成 TTS** | 接入 Edge-TTS / VITS，让 NPC 真正"说话" |

---

## 📄 License

MIT

---

*Made with ❤️ by [Vyxmax] — 2026*
