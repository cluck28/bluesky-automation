def ids(store, state="queued"):
    return [post["id"] for post in store.posts(state)]


def test_caption_moves_post_in_and_out_of_queue(store):
    a = store.add_post("a.jpg", "  ")
    b = store.add_post("b.jpg", "b")
    assert (ids(store, "draft"), ids(store)) == ([a], [b])
    assert store.set_caption(a, " a ")
    assert ids(store) == [b, a]
    assert store.get(a)["caption"] == "a"
    assert store.set_caption(b, "")
    assert (ids(store, "draft"), ids(store)) == ([b], [a])


def test_reorder_ignores_unknown_and_keeps_unlisted(store):
    a, b, c = (store.add_post(f"{n}.jpg", n) for n in "abc")
    store.reorder([c, 999, a, c])
    assert ids(store) == [c, a, b]


def test_post_being_sent_cannot_be_changed(store):
    a = store.add_post("a.jpg", "a")
    store.add_week("2026-12-21", [(100, None)])
    assert store.claim(100, "key", 100, 300)["rkey"] is None
    assert not store.set_caption(a, "new")
    assert not store.remove(a)
    assert not store.retry(a)
    assert store.get(a)["caption"] == "a"


def test_slot_can_only_be_claimed_once(store):
    store.add_post("a.jpg", "a")
    store.add_post("b.jpg", "b")
    store.add_week("2026-12-21", [(100, None)])
    assert store.claim(100, "key", 100, 300)
    assert store.claim(100, "key2", 100, 300) is None


def test_retry_goes_first_and_keeps_bluesky_id(store):
    a = store.add_post("a.jpg", "a")
    b = store.add_post("b.jpg", "b")
    store.add_week("2026-12-21", [(100, None)])
    store.claim(100, "key", 100, 300)
    store.mark_failed(a, "reason")
    assert store.retry(a)
    assert ids(store) == [a, b]
    assert store.get(a)["rkey"] == "key" and store.get(a)["error"] is None
