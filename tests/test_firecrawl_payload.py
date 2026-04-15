from app.services.firecrawl import extract_markdown_from_webhook


def test_extract_markdown_from_data_object():
    payload = {"data": {"url": "https://example.com", "markdown": "# ola"}}
    url, md = extract_markdown_from_webhook(payload)

    assert url == "https://example.com"
    assert md == "# ola"


def test_extract_markdown_from_data_list():
    payload = {"data": [{"markdown": "# a"}, {"markdown": "# b"}]}
    url, md = extract_markdown_from_webhook(payload)

    assert url is None
    assert "# a" in md and "# b" in md
