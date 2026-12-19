import io
import os

import pytest
from PIL import Image

import app as app_module


def photo(format="JPEG"):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, format)
    buffer.seek(0)
    return buffer


def test_upload_dropzone(render):
    html = render("upload.html", path="/upload")
    assert 'class="m-dropzone' in html
    assert 'type="file" name="file"' in html
    assert 'id="upload-submit"' in html and "disabled" in html


def test_same_filename_twice_keeps_both_photos(client, store):
    for _ in range(2):
        r = client.post("/upload", data={"file": (photo(), "IMG_1.JPEG")})
        assert r.status_code == 302 and r.location == "/schedule"
    paths = {post["path"] for post in store.posts("draft")}
    assert len(paths) == 2
    for path in paths:
        folder = app_module.app.config["UPLOAD_FOLDER"]
        saved = os.path.join(folder, os.path.basename(path))
        assert Image.open(saved).size == (8, 8)


@pytest.mark.parametrize(
    "data, name, message",
    [
        (photo("GIF"), "a.gif", "Videos and GIFs"),
        (io.BytesIO(b"video"), "a.mp4", "Videos and GIFs"),
        (io.BytesIO(b"not a photo"), "a.jpg", "can&#39;t be read"),
        (photo("GIF"), "renamed.jpg", "can&#39;t be read"),
        (io.BytesIO(b""), "", "Choose a photo"),
    ],
)
def test_unpostable_files_are_refused(client, store, data, name, message):
    r = client.post("/upload", data={"file": (data, name)})
    assert r.status_code == 400 and message in r.get_data(as_text=True)
    assert store.posts("draft") == []


def test_gallery_labels(client, store, monkeypatch):
    monkeypatch.setattr(app_module, "get_user_feed", lambda: [])
    store.add_post("uploads/a.jpg", "")
    store.add_post("uploads/b.jpg", "b")
    html = client.get("/gallery").get_data(as_text=True)
    assert '<span class="m-when">Needs a caption</span>' in html
    assert '<span class="m-when">Week of' in html
