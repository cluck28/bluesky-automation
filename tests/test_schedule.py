import math

ITEMS = [
    {
        "path": "uploads/a.jpg",
        "text": 'He said "hi" & <b>',
        "date": "2026-12-14 10:00:00",
        "status": "Next Day!",
    },
    {"path": "uploads/b.jpg", "text": math.nan, "date": math.nan, "status": math.nan},
]


def test_card_structure(render):
    html = render("_sortable_list.html", media_items=ITEMS)
    assert html.count('class="m-grip"') == 2 and html.count('class="m-edit"') == 2
    assert "Next up" in html and "#2" in html
    assert "Mon 10:00" in html and "TBD" in html and "Pending" in html
    assert "contenteditable" not in html


def test_missing_caption_never_shows_nan(render):
    html = render("_sortable_list.html", media_items=ITEMS)
    assert "nan" not in html.lower()
    assert "Add a caption" in html and 'data-text=""' in html


def test_caption_escaped_in_attribute(render):
    html = render("_sortable_list.html", media_items=ITEMS)
    assert 'data-text="He said &#34;hi&#34; &amp; &lt;b&gt;"' in html


def test_page_has_sheet_and_grip_handle(client, write_schedule):
    write_schedule(ITEMS[:1])
    html = client.get("/schedule").get_data(as_text=True)
    assert 'id="caption-sheet"' in html and 'id="caption-input"' in html
    assert 'handle: ".m-grip"' in html


def test_update_text_round_trip(client, write_schedule):
    write_schedule(ITEMS)
    r = client.post("/update_text", json={"id": "uploads/b.jpg", "text": "It's <new>"})
    assert 'data-text="It&#39;s &lt;new&gt;"' in r.get_data(as_text=True)
