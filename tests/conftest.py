"""
pytest fixtures
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from server import app as flask_app
from db.database import init_db


@pytest.fixture
def app():
    """创建测试用 Flask app，使用临时数据库。"""
    with tempfile.TemporaryDirectory() as tmpdir:
        config.PROJECT_ROOT = tmpdir
        data_dir = os.path.join(tmpdir, "data")
        os.makedirs(data_dir, exist_ok=True)
        init_db()
        flask_app.config["TESTING"] = True
        yield flask_app
        # 清理
        from db.database import _local
        if hasattr(_local, "conn") and _local.conn:
            _local.conn.close()
            _local.conn = None
        from server import _brain_cache
        _brain_cache.clear()
        import server
        server._template_cache = None


@pytest.fixture
def client(app):
    return app.test_client()
