def test_upload_dropzone(render):
    html = render("upload.html", path="/upload")
    assert 'class="m-dropzone' in html
    assert 'type="file" name="file"' in html
    assert 'id="upload-submit"' in html and "disabled" in html


def test_gallery_day_label_and_likes(render):
    media = [
        {
            "path": "uploads/a.jpg",
            "text": "x",
            "date": "2026-12-14 10:00:00",
            "status": "Next Day!",
        }
    ]
    html = render(
        "gallery.html",
        path="/gallery",
        media_paths=media,
        external_paths=["https://e/x.jpg"],
        likes=[42],
    )
    assert '<span class="m-when">Mon</span>' in html
    assert 'class="m-likes"' in html and "42" in html
