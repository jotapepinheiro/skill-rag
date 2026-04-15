from __future__ import annotations

_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", "! ", "? ", " ", "")


def _split_recursive(text: str, max_chars: int, separators: tuple[str, ...]) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    sep = separators[0]
    rest = separators[1:]

    if sep == "":
        return [text[i : i + max_chars] for i in range(0, len(text), max_chars)]

    parts = text.split(sep)
    atoms: list[str] = []
    for part in parts:
        if not part:
            continue
        if len(part) <= max_chars:
            atoms.append(part)
        else:
            atoms.extend(_split_recursive(part, max_chars, rest))
    return atoms


def _overlap_tail(text: str, overlap: int) -> str:
    if overlap <= 0 or not text:
        return ""
    if len(text) <= overlap:
        return text.strip()

    candidate = text[-overlap:]
    for marker in (". ", "! ", "? ", "\n"):
        idx = candidate.find(marker)
        if 0 <= idx < len(candidate) - len(marker):
            return candidate[idx + len(marker) :].strip()

    sp = candidate.find(" ")
    if 0 <= sp < len(candidate) - 1:
        return candidate[sp + 1 :].strip()
    return candidate.strip()


def chunk_markdown(text: str, max_chars: int = 768, overlap: int = 80) -> list[str]:
    cleaned = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not cleaned:
        return []
    if max_chars <= 0:
        return [cleaned]

    overlap = max(0, min(overlap, max_chars - 1))
    atoms = [a for a in _split_recursive(cleaned, max_chars, _SEPARATORS) if a.strip()]

    chunks: list[str] = []
    current = ""

    for atom in atoms:
        candidate = atom if not current else f"{current} {atom}"
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)
            tail = _overlap_tail(current, overlap)
            seeded = f"{tail} {atom}".strip() if tail else atom
            current = seeded if len(seeded) <= max_chars else atom
        else:
            current = atom

    if current.strip():
        chunks.append(current)

    return chunks


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)
