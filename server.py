"""
RoleForge — AI 角色对话系统（Flask + SQLite）。

架构:
  db/          → SQLite 数据访问层
  brain/       → NPC 大脑（心情 + 记忆 + LLM）
  memory/      → 内存数据结构（NPCMemory, MemoryStore）
  npc_templates/ → NPC JSON 模板（热插拔）

启动:  python server.py  (默认 5000 端口)
"""

import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

import config
from brain.api import create_provider
from brain.engine import BrainEngine
from brain.mood import MoodEngine
from memory.store import (
    MemoryStore, NPCMemory, ConversationTurn, KeyMemory, KeyMemoryExtractor,
)
from db.database import (
    init_db,
    get_or_create_session, update_session_mood,
    add_conversation_turn, get_all_turns, count_turns,
    add_key_memory, get_key_memories, reset_session_data,
)

app = Flask(__name__, static_folder=None)
CORS(app)

TEMPLATES_DIR = Path(__file__).parent / "npc_templates"
DATA_DIR = str(Path(__file__).parent / "data")

# 模板缓存
_template_cache: dict[str, dict] | None = None

# 内存中的 BrainEngine 缓存（加速，数据同时持久化在 SQLite）
# key = "session_id:npc_id"
_brain_cache: dict[str, BrainEngine] = {}


# ═══════════════════════════════════════════════════════
# 模板加载
# ═══════════════════════════════════════════════════════

def _load_templates() -> dict[str, dict]:
    global _template_cache
    if _template_cache is not None:
        return _template_cache
    tpls: dict[str, dict] = {}
    if TEMPLATES_DIR.exists():
        for f in sorted(TEMPLATES_DIR.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                data["_filename"] = f.name
                tpls[data.get("id", f.stem)] = data
            except Exception as e:
                print(f"  skip {f.name}: {e}")
    _template_cache = tpls
    return tpls


def _invalidate_cache() -> None:
    global _template_cache
    _template_cache = None


# ═══════════════════════════════════════════════════════
# Brain 会话管理（session_id 代替 user_id）
# ═══════════════════════════════════════════════════════

ANON_USER_ID = 0  # 匿名用户 ID，所有未登录用户共享这个 ID


def _load_brain(session_id: str, npc_id: str) -> BrainEngine:
    """
    获取或创建 BrainEngine 会话。
    key = session_id:npc_id，每个浏览器 tab 独立。
    数据持久化在 SQLite（通过 ANON_USER_ID）。
    """
    cache_key = f"{session_id}:{npc_id}"
    if cache_key in _brain_cache:
        return _brain_cache[cache_key]

    tpls = _load_templates()
    tpl = tpls.get(npc_id)
    if not tpl:
        raise ValueError(f"NPC '{npc_id}' 不存在")

    # 获取或创建数据库会话
    session = get_or_create_session(
        ANON_USER_ID, npc_id,
        npc_name=tpl["name"],
        npc_role=tpl["role"],
        npc_location=tpl["location"],
        initial_mood=tpl.get("initial_mood", config.MOOD_INITIAL),
    )
    db_sid = session["id"]

    # 构建 NPCMemory，从 DB 恢复历史
    npc_memory = _build_npc_memory(tpl)
    for t in get_all_turns(db_sid):
        npc_memory.add_turn(ConversationTurn(
            speaker=t["speaker"], content=t["content"],
            emotion=t.get("emotion", ""),
        ))
    for m in get_key_memories(db_sid):
        npc_memory.key_memories.append(KeyMemory(
            topic=m["topic"], content=m["content"],
            turn=m.get("turn", 0),
        ))

    # 心情引擎
    mood_profile = dict(tpl.get("mood_profile", {}))
    mood_profile["speech_style"] = tpl.get("speech_style", {})
    mood = MoodEngine(initial_mood=session["mood_value"])
    mood.custom_profile = mood_profile
    mood._tier_cache = mood._compute_tier()

    provider = create_provider(config.API_TYPE)
    store = MemoryStore(data_dir=DATA_DIR)
    engine = BrainEngine(
        npc=npc_memory, provider=provider,
        memory_store=store, mood=mood, npc_id=npc_id,
    )
    engine._db_session_id = db_sid

    print(f"  [Session] {npc_id} sid={session_id} "
          f"turns={len(npc_memory.conversation_history)} "
          f"mood={session['mood_value']}")

    _brain_cache[cache_key] = engine
    return engine


def _build_npc_memory(tpl: dict) -> NPCMemory:
    store = MemoryStore(data_dir=DATA_DIR)
    return store.create_npc(
        name=tpl["name"], role=tpl["role"], location=tpl["location"],
        backstory=tpl["backstory"], personality=tpl["personality"],
        world_setting=tpl.get("world_setting", ""),
        knowledge=tpl.get("knowledge", []),
    )


def _save_new_turns(engine: BrainEngine) -> None:
    """增量保存对话轮次和心情到 SQLite。"""
    sid = getattr(engine, "_db_session_id", None)
    if sid is None:
        return
    db_count = count_turns(sid)
    all_turns = engine.npc.conversation_history
    for i in range(db_count, len(all_turns)):
        t = all_turns[i]
        add_conversation_turn(
            sid, t.speaker, t.content, t.emotion, turn_number=i + 1,
        )
    update_session_mood(sid, engine.mood.value)
    # 增量保存记忆
    existing = {(m["topic"], m["content"]) for m in get_key_memories(sid)}
    for m in engine.npc.key_memories:
        if (m.topic, m.content) not in existing:
            add_key_memory(sid, m.topic, m.content, m.turn)


# ═══════════════════════════════════════════════════════
# Routes — 页面
# ═══════════════════════════════════════════════════════

@app.route("/")
def index():
    return send_from_directory(str(Path(__file__).parent), "index.html")


# ═══════════════════════════════════════════════════════
# Routes — NPC
# ═══════════════════════════════════════════════════════

@app.route("/api/npcs")
def list_npcs():
    npcs = []
    for tid, t in _load_templates().items():
        npcs.append({
            "id": tid,
            "name": t.get("name", tid),
            "role": t.get("role", ""),
            "location": t.get("location", ""),
            "personality": t.get("personality", "")[:80] + "...",
        })
    return jsonify(npcs)


@app.route("/api/npcs/<npc_id>")
def get_npc(npc_id):
    t = _load_templates().get(npc_id)
    if not t:
        return jsonify({"error": "NPC 不存在"}), 404
    return jsonify(t)


@app.route("/api/npcs/<npc_id>/full")
def get_npc_full(npc_id):
    """返回 NPC 完整状态（含对话历史），供前端刷新后恢复。"""
    sid = request.args.get("session", "default")
    try:
        brain = _load_brain(sid, npc_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404

    tpl = _load_templates().get(npc_id, {})
    history = [
        {"speaker": t.speaker, "content": t.content, "emotion": t.emotion}
        for t in brain.npc.conversation_history
    ]

    return jsonify({
        "id": npc_id,
        "name": brain.npc.name,
        "role": brain.npc.role,
        "mood": brain.mood.to_dict(),
        "turn_count": brain.turn_count,
        "key_memories": [
            {"topic": m.topic, "content": m.content, "turn": m.turn}
            for m in brain.key_memories
        ],
        "conversation_history": history,
        "template": {k: v for k, v in tpl.items() if not k.startswith("_")},
    })


# ═══════════════════════════════════════════════════════
# Routes — 聊天
# ═══════════════════════════════════════════════════════

@app.route("/api/chat", methods=["POST"])
def chat():
    """发送消息给 NPC，返回回复。"""
    data = request.get_json()
    if not data or "message" not in data:
        return jsonify({"error": "请提供消息内容"}), 400

    npc_id = data.get("npc_id", "alchemist")
    session_id = data.get("session", "default")
    player_input = data["message"].strip()
    if not player_input:
        return jsonify({"error": "消息不能为空"}), 400

    # 加载会话
    try:
        brain = _load_brain(session_id, npc_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404

    # 调用 AI
    try:
        response = brain.think(player_input)
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"AI 响应失败: {e}"}), 500

    # 持久化
    _save_new_turns(brain)
    brain.save_memory()

    history = [
        {"speaker": t.speaker, "content": t.content, "emotion": t.emotion}
        for t in brain.npc.conversation_history
    ]

    return jsonify({
        "content": response["content"],
        "emotion": response.get("emotion", ""),
        "mood": brain.mood.to_dict(),
        "key_memories": [
            {"topic": m.topic, "content": m.content, "turn": m.turn}
            for m in brain.key_memories
        ],
        "turn_count": brain.turn_count,
        "conversation_history": history,
    })


@app.route("/api/chat/reset", methods=["POST"])
def reset_chat():
    """重置对话 —— 清空历史，心情回到初始值。"""
    data = request.get_json() or {}
    npc_id = data.get("npc_id", "alchemist")
    session_id = data.get("session", "default")

    cache_key = f"{session_id}:{npc_id}"
    engine = _brain_cache.pop(cache_key, None)
    if engine and hasattr(engine, "_db_session_id"):
        reset_session_data(engine._db_session_id)
        update_session_mood(engine._db_session_id, config.MOOD_INITIAL)

    return jsonify({"ok": True})


# ═══════════════════════════════════════════════════════
# Routes — 模板 CRUD
# ═══════════════════════════════════════════════════════

@app.route("/api/templates", methods=["GET"])
def list_templates():
    return jsonify(list(_load_templates().values()))


@app.route("/api/templates/<template_id>", methods=["GET"])
def get_template(template_id):
    t = _load_templates().get(template_id)
    if not t:
        return jsonify({"error": "not found"}), 404
    return jsonify(t)


@app.route("/api/templates", methods=["POST"])
def create_template():
    data = request.get_json()
    if not data or "id" not in data:
        return jsonify({"error": "need id"}), 400
    template_id = data["id"]
    data.setdefault("name", data["id"])
    data.setdefault("role", "")
    data.setdefault("location", "")
    data.setdefault("backstory", "")
    data.setdefault("personality", "")
    data.setdefault("world_setting", "")
    data.setdefault("knowledge", [])
    data.setdefault("speech_style", {"good_mood": "", "normal": "", "bad_mood": "", "furious": ""})
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    (TEMPLATES_DIR / f"{template_id}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    _invalidate_cache()
    return jsonify({"ok": True, "id": template_id})


@app.route("/api/templates/<template_id>", methods=["PUT"])
def update_template(template_id):
    data = request.get_json()
    if not data:
        return jsonify({"error": "need json"}), 400
    fpath = TEMPLATES_DIR / f"{template_id}.json"
    if not fpath.exists():
        return jsonify({"error": "not found"}), 404
    existing = json.loads(fpath.read_text(encoding="utf-8"))
    existing.update(data)
    existing["id"] = template_id
    fpath.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    _invalidate_cache()
    return jsonify({"ok": True, "id": template_id})


@app.route("/api/templates/<template_id>", methods=["DELETE"])
def delete_template(template_id):
    fpath = TEMPLATES_DIR / f"{template_id}.json"
    if not fpath.exists():
        return jsonify({"error": "not found"}), 404
    fpath.unlink()
    _invalidate_cache()
    return jsonify({"ok": True})


@app.route("/api/templates/<template_id>/duplicate", methods=["POST"])
def duplicate_template(template_id):
    tpls = _load_templates()
    t = tpls.get(template_id)
    if not t:
        return jsonify({"error": "not found"}), 404
    new_id = f"{template_id}_copy"
    c = 1
    while (TEMPLATES_DIR / f"{new_id}.json").exists():
        c += 1
        new_id = f"{template_id}_copy{c}"
    new_t = {**t, "id": new_id, "name": f"{t.get('name', template_id)} (copy)"}
    new_t.pop("_filename", None)
    (TEMPLATES_DIR / f"{new_id}.json").write_text(
        json.dumps(new_t, ensure_ascii=False, indent=2), encoding="utf-8")
    _invalidate_cache()
    return jsonify({"ok": True, "id": new_id})


# ═══════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════

if __name__ == "__main__":
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)
    init_db()

    port = int(os.environ.get("PORT", 5000))
    print()
    print("=" * 55)
    print(f"  RoleForge  ->  http://0.0.0.0:{port}")
    print(f"  API       ->  /api/npcs  /api/chat")
    print(f"  Templates ->  {TEMPLATES_DIR}")
    print(f"  Database  ->  {DATA_DIR}/app.db")
    print("=" * 55)
    app.run(host="0.0.0.0", port=port, debug=False)
