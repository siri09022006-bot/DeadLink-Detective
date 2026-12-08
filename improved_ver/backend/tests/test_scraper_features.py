from app.services.scraper import anchor_exists, parse_page


HTML = """
<html><body>
  <h2 id="intro">Intro</h2><a name="legacy"></a>
  <a href="#intro">ok</a><a href="#missing">bad</a><a href="#top">top</a><a href="#/router">spa</a><a href="#">empty</a>
  <a href="/guide#install">other page</a><a href="https://other.example/x#frag">external</a>
  <img src="/logo.png"><img src="https://cdn.example/a.jpg"><img src="data:image/png;base64,AAAA">
  <img data-src="/lazy.png"><img src="">
</body></html>
"""


def test_parse_page_collects_images_ids_and_anchor_refs():
    page = parse_page(HTML, "https://example.com/start")

    assert [i["url"] for i in page.images] == ["https://example.com/logo.png", "https://cdn.example/a.jpg", "https://example.com/lazy.png"]
    assert page.images[0]["link_type"] == "Internal" and page.images[1]["link_type"] == "External"
    assert {"intro", "legacy"} <= page.ids
    # "#", "#top", "#/router" and external pages are not anchor checks
    assert page.anchor_refs == [("https://example.com/start", "intro"), ("https://example.com/start", "missing"),
                                ("https://example.com/guide", "install")]


def test_anchor_exists_handles_percent_encoding():
    assert anchor_exists("intro", {"intro"})
    assert anchor_exists("caf%C3%A9", {"café"})
    assert not anchor_exists("nope", {"intro"})
