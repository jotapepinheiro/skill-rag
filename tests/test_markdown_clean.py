from app.services.markdown_clean import clean_markdown


def test_removes_images():
    text = "antes ![alt text](https://aws.s3/url-gigante?sig=abc) depois"
    assert clean_markdown(text) == "antes  depois"


def test_removes_empty_links():
    text = 'titulo [](https://example.com/#anchor "titulo")\ntexto'
    out = clean_markdown(text)
    assert "https://example.com" not in out
    assert "titulo" in out
    assert "texto" in out


def test_unwraps_links_keeping_text():
    text = "veja [documentação oficial](https://example.com) agora"
    assert clean_markdown(text) == "veja documentação oficial agora"


def test_strips_markdown_escapes():
    text = r"1\. primeiro item \- detalhe"
    assert clean_markdown(text) == "1. primeiro item - detalhe"


def test_removes_html_comments():
    text = "conteudo\n<!-- Página 61 de 281 -->\nmais conteudo"
    out = clean_markdown(text)
    assert "Página 61" not in out
    assert "conteudo" in out


def test_removes_delimiter_lines():
    text = "titulo\n===\nparagrafo\n---\noutro"
    out = clean_markdown(text)
    assert "===" not in out
    assert "---" not in out
    assert "titulo" in out and "paragrafo" in out


def test_collapses_multiple_newlines():
    text = "a\n\n\n\n\nb"
    assert clean_markdown(text) == "a\n\nb"


def test_preserves_code_blocks_untouched():
    text = "prosa [link](http://x)\n```python\nx = [1](2)\n```\nfim"
    out = clean_markdown(text)
    assert "```python\nx = [1](2)\n```" in out
    assert "prosa link" in out


def test_preserves_headers_and_lists():
    text = "# Titulo\n\n- item 1\n- item 2\n\n## Sub\n\n**bold** e *italic*"
    out = clean_markdown(text)
    assert "# Titulo" in out
    assert "- item 1" in out
    assert "## Sub" in out
    assert "**bold**" in out


def test_removes_empty_headers():
    text = "# Real\n\n###\n\nparagrafo\n\n####   \n\nfim"
    out = clean_markdown(text)
    assert "# Real" in out
    assert "###" not in out
    assert "####" not in out
    assert "paragrafo" in out and "fim" in out


def test_strips_yaml_frontmatter():
    text = '---\nsource_uri: "https://x"\ntitle: "T"\n---\n\n# Real\n\ncorpo'
    out = clean_markdown(text)
    assert out.startswith("# Real")
    assert "source_uri" not in out
    assert "corpo" in out


def test_converts_setext_headers_to_atx():
    text = "Titulo\n======\n\ncorpo\n\nSub\n---\n\nmais"
    out = clean_markdown(text)
    assert "# Titulo" in out
    assert "## Sub" in out
    assert "======" not in out
    assert "\n---\n" not in out


def test_normalizes_header_jumps():
    text = "### Nivel Tres\n\nconteudo\n\n##### Pulo\n\nfim"
    out = clean_markdown(text)
    assert "# Nivel Tres" in out
    assert "## Pulo" in out
    assert "#####" not in out


def test_header_normalization_preserves_valid_hierarchy():
    text = "# A\n\n## B\n\n### C\n\n## D"
    out = clean_markdown(text)
    assert "# A" in out
    assert "## B" in out
    assert "### C" in out
    assert "## D" in out


def test_empty_input():
    assert clean_markdown("") == ""
    assert clean_markdown("   \n\n  ") == ""
