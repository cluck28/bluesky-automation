import os
import tempfile

# config.py reads ROOT_DIR at import time, so point it at a scratch tree
# before anything imports the app. load_dotenv() does not override this.
_ROOT = tempfile.mkdtemp(prefix="bluesky-tests-")
os.environ["ROOT_DIR"] = _ROOT

import pytest  # noqa: E402
from flask import render_template  # noqa: E402

import app as app_module  # noqa: E402
from scheduler.store import Store  # noqa: E402


@pytest.fixture
def app():
    return app_module.app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def store(tmp_path, monkeypatch):
    """An empty queue, also used by the web app."""
    fresh = Store(str(tmp_path / "data" / "queue.db"))
    monkeypatch.setattr(app_module, "store", fresh)
    return fresh


@pytest.fixture
def render(app):
    def _render(template, path="/", **ctx):
        with app.test_request_context(path):
            return render_template(template, **ctx)

    return _render
