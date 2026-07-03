"""聊天 API 测试（Mock 模式）"""
import pytest


class TestChatAPI:

    def test_chat_sends_and_responds(self, client):
        resp = client.post("/api/chat", json={
            "npc_id": "alchemist", "message": "你好", "session": "t1"
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert "content" in data and len(data["content"]) > 0
        assert "emotion" in data

    def test_chat_returns_mood(self, client):
        resp = client.post("/api/chat", json={
            "npc_id": "alchemist", "message": "你好", "session": "t2"
        })
        data = resp.get_json()
        assert "mood" in data and "value" in data["mood"] and "tier" in data["mood"]

    def test_chat_accumulates_turns(self, client):
        s = "t-acc"
        t1 = client.post("/api/chat", json={"npc_id":"alchemist","message":"a","session":s}).get_json()["turn_count"]
        t2 = client.post("/api/chat", json={"npc_id":"alchemist","message":"b","session":s}).get_json()["turn_count"]
        assert t2 > t1

    def test_full_endpoint_returns_history(self, client):
        s = "t-full"
        client.post("/api/chat", json={"npc_id":"alchemist","message":"hi","session":s})
        resp = client.get(f"/api/npcs/alchemist/full?session={s}")
        assert resp.status_code == 200
        assert len(resp.get_json()["conversation_history"]) >= 2

    def test_reset_clears_history(self, client):
        s = "t-reset"
        client.post("/api/chat", json={"npc_id":"alchemist","message":"hi","session":s})
        assert client.post("/api/chat/reset", json={"npc_id":"alchemist","session":s}).get_json()["ok"]
        r = client.get(f"/api/npcs/alchemist/full?session={s}")
        assert len(r.get_json()["conversation_history"]) == 0

    def test_empty_message_rejected(self, client):
        assert client.post("/api/chat", json={
            "npc_id":"alchemist","message":"   ","session":"te"
        }).status_code == 400

    def test_nonexistent_npc(self, client):
        resp = client.post("/api/chat", json={
            "npc_id":"no_such","message":"hi","session":"tn"
        })
        assert resp.status_code == 404
