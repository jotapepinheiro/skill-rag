from app.services.chunking import chunk_markdown


def test_chunk_markdown_returns_chunks():
    text = "# Titulo\n\n" + "paragrafo " * 400
    chunks = chunk_markdown(text, max_chars=300, overlap=50)

    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)
    assert all(len(chunk) <= 300 for chunk in chunks)


def test_chunk_markdown_has_overlap_between_consecutive_chunks():
    sentences = ". ".join(f"frase numero {i} com algum conteudo" for i in range(60)) + "."
    chunks = chunk_markdown(sentences, max_chars=200, overlap=40)

    assert len(chunks) > 1
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        tail = prev[-40:].strip()
        head = nxt[: len(tail) + 20]
        shared = any(token in head for token in tail.split() if len(token) > 3)
        assert shared, f"sem overlap entre chunks:\nprev={prev!r}\nnext={nxt!r}"


def test_chunk_markdown_respects_paragraph_boundaries_when_possible():
    paragraphs = [f"Paragrafo {i} " + "palavra " * 10 for i in range(5)]
    text = "\n\n".join(paragraphs)
    chunks = chunk_markdown(text, max_chars=500, overlap=50)

    assert chunks
    assert "Paragrafo 0" in chunks[0]


def test_chunk_markdown_empty_text():
    assert chunk_markdown("", max_chars=200, overlap=20) == []
    assert chunk_markdown("   \n  \n", max_chars=200, overlap=20) == []
