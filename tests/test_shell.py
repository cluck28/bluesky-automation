def test_tab_bar_links_and_active(render):
    html = render("upload.html", path="/upload")
    for href in ("/upload", "/schedule", "/gallery", "/analytics", "/engagement"):
        assert f'href="{href}"' in html
    assert 'class="m-tab active" href="/upload" aria-current="page"' in html
    assert html.count('aria-current="page"') == 1


def test_desktop_navbar_kept_and_phone_bars_hidden_on_lg(render):
    html = render("upload.html", path="/upload")
    assert "navbar navbar-expand-lg" in html
    assert 'class="m-tabbar d-lg-none"' in html
    assert 'class="m-titlebar d-lg-none"' in html


def test_page_title_and_single_font_awesome(render):
    html = render("upload.html", path="/upload")
    assert '<h1 class="m-title">Upload</h1>' in html
    assert html.count("font-awesome") == 1
    assert "css/mobile.css" in html
