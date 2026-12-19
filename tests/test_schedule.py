import time


def test_page_shows_every_kind_of_post(client, store):
    failed = store.add_post("uploads/f.jpg", "broken")
    store.add_week("2026-12-14", [(1, None)])
    store.claim(1, "key", 1, 300)
    store.mark_failed(failed, "The photo file is missing")
    store.add_post("uploads/a.jpg", "first")
    store.add_post("uploads/b.jpg", "")
    soon = int(time.time()) + 3600
    store.add_week("2026-12-21", [(soon, None), (soon + 86400, None)])
    store.set_status("problem", "Bluesky rejected the login.")
    html = client.get("/schedule").get_data(as_text=True)
    for text in (
        "Bluesky rejected the login.",
        "The photo file is missing",
        "Needs a caption",
        "Next up",
        "Nothing ready for this slot",
        'handle: ".m-grip"',
        'id="caption-input"',
    ):
        assert text in html
    # Only the queued post can be dragged, and only the failed one retried.
    assert html.count('class="m-grip"') == 1
    assert html.count('data-action="retry" ') == 1
    assert "Queue Rules" not in html


def test_empty_queue_before_scheduler_has_run(client, store):
    r = client.get("/schedule")
    assert r.status_code == 200 and "The queue is empty" in r.get_data(as_text=True)


def test_caption_round_trip_is_escaped(client, store):
    post = store.add_post("uploads/a.jpg")
    caption = 'It\'s "new" & <b>'
    html = client.post(
        "/update_text", json={"id": str(post), "text": caption}
    ).get_data(as_text=True)
    assert 'data-text="It&#39;s &#34;new&#34; &amp; &lt;b&gt;"' in html
    assert store.posts("queued")[0]["caption"] == caption


def test_caption_limit(client, store):
    post = store.add_post("uploads/a.jpg")
    r = client.post("/update_text", json={"id": post, "text": "x" * 301})
    assert r.status_code == 400 and "300" in r.get_data(as_text=True)
    r = client.post("/update_text", json={"id": post, "text": "x" * 300})
    assert r.status_code == 200


def test_reorder_remove_and_retry(client, store):
    a = store.add_post("uploads/a.jpg", "a")
    b = store.add_post("uploads/b.jpg", "b")
    html = client.post("/update_order", json={"order": [str(b), str(a)]}).get_data(
        as_text=True
    )
    assert html.index(f'data-id="{b}"') < html.index(f'data-id="{a}"')
    assert client.post("/remove", json={"id": b}).status_code == 200
    assert [p["id"] for p in store.posts("queued")] == [a]
    store.mark_failed(a, "x")
    assert client.post("/retry", json={"id": a}).status_code == 200
    assert [p["id"] for p in store.posts("queued")] == [a]


def test_changing_a_post_being_sent_is_refused(client, store):
    a = store.add_post("uploads/a.jpg", "a")
    store.add_week("2026-12-21", [(1, None)])
    store.claim(1, "key", 1, 300)
    for url in ("/update_text", "/remove", "/retry"):
        r = client.post(url, json={"id": a, "text": "new"})
        assert r.status_code == 409 and "being sent" in r.get_data(as_text=True)
    assert 'data-action="edit" ' not in client.get("/schedule").get_data(as_text=True)


def test_settings_are_saved_and_shown(client, store):
    assert "3 a week · 6:00-14:00" in client.get("/schedule").get_data(as_text=True)
    form = {"per_week": "5", "first_hour": "8", "last_hour": "20"}
    r = client.post("/settings", data=form, follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "5 a week · 8:00-20:00" in html
    assert "Nothing ready for this slot" in html


def test_bad_settings_show_why(client, store):
    form = {"per_week": "3", "first_hour": "14", "last_hour": "6"}
    r = client.post("/settings", data=form)
    html = r.get_data(as_text=True)
    assert r.status_code == 400 and "must be after" in html
    assert "3 a week · 6:00-14:00" in html
