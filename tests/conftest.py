import os
import tempfile

# config.py reads ROOT_DIR at import time, so point it at a scratch tree
# before anything imports the app. load_dotenv() does not override this.
_ROOT = tempfile.mkdtemp(prefix="bluesky-tests-")
os.environ["ROOT_DIR"] = _ROOT
_SCHEDULE_DIR = os.path.join(_ROOT, "src", "static", "schedule")
os.makedirs(_SCHEDULE_DIR)
for _name in ("schedule.csv", "rules.csv"):
    with open(os.path.join(_SCHEDULE_DIR, _name), "w") as fh:
        fh.write("path,text,date,status\n")

import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from flask import render_template  # noqa: E402

import app as app_module  # noqa: E402
import config  # noqa: E402


@pytest.fixture
def app():
    return app_module.app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def write_schedule():
    def _write(rows):
        pd.DataFrame(rows, columns=["path", "text", "date", "status"]).to_csv(
            config.SCHEDULE_FOLDER, index=False
        )

    return _write


@pytest.fixture
def render(app):
    def _render(template, path="/", **ctx):
        with app.test_request_context(path):
            return render_template(template, **ctx)

    return _render
