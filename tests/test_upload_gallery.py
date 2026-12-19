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


def send(client, data, name, caption="", upload_id="a" * 32):
    form = {"file": (data, name), "caption": caption, "id": upload_id}
    return client.post("/upload", data=form)


def test_upload_page_takes_several_photos(client):
    html = client.get("/upload").get_data(as_text=True)
    assert 'class="m-dropzone' in html
    assert 'accept="image/jpeg,image/png" multiple' in html
    assert "const MAX_CAPTION = 300;" in html


def test_captioned_photos_are_queued_in_order_and_others_held(client, store):
    for i, caption in enumerate(["one", " ", "three"]):
        # Phones often give every photo the same name.
        r = send(client, photo(), "image.JPG", caption, f"{i:032x}")
        assert r.status_code == 201
    assert [p["caption"] for p in store.posts("queued")] == ["one", "three"]
    assert len(store.posts("draft")) == 1
    folder = app_module.app.config["UPLOAD_FOLDER"]
    for post in store.posts("queued", "draft"):
        saved = os.path.join(folder, os.path.basename(post["path"]))
        assert Image.open(saved).size == (8, 8)


def test_sending_a_photo_again_adds_nothing(client, store):
    for _ in range(2):
        assert send(client, photo(), "a.jpg", "one").status_code == 201
    assert len(store.posts("queued")) == 1


@pytest.mark.parametrize(
    "data, name, message",
    [
        (photo("GIF"), "a.gif", "Videos and GIFs"),
        (io.BytesIO(b"video"), "a.mp4", "Videos and GIFs"),
        (io.BytesIO(b"not a photo"), "a.jpg", "can't be read"),
        (photo("GIF"), "renamed.jpg", "can't be read"),
        (io.BytesIO(b""), "", "Choose a photo"),
    ],
)
def test_unpostable_files_are_refused(client, store, data, name, message):
    r = send(client, data, name)
    assert r.status_code == 400 and message in r.get_data(as_text=True)
    assert store.posts("draft") == []


@pytest.mark.parametrize(
    "caption, upload_id, message",
    [
        ("x" * 301, "a" * 32, "up to 300"),
        ("ok", "", "Reload the page"),
        ("ok", "../../evil", "Reload the page"),
    ],
)
def test_bad_caption_or_id_is_refused(client, store, caption, upload_id, message):
    r = send(client, photo(), "a.jpg", caption, upload_id)
    assert r.status_code == 400 and message in r.get_data(as_text=True)
    assert store.posts("draft", "queued") == []


def test_gallery_labels(client, store, monkeypatch):
    monkeypatch.setattr(app_module, "get_user_feed", lambda: [])
    store.add_post("uploads/a.jpg", "")
    store.add_post("uploads/b.jpg", "b")
    html = client.get("/gallery").get_data(as_text=True)
    assert '<span class="m-when">Needs a caption</span>' in html
    assert '<span class="m-when">Week of' in html
