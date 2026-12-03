import re
from collections.abc import Iterator
from dataclasses import dataclass

CHUNK_MAX_CHARS = 600
CHUNK_OVERLAP_CHARS = 60
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
QUESTION = re.compile(r"^(?:\*\*)?(?:问\s*[:：]|Q\s*[:：])", re.IGNORECASE)
PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n+")
SENTENCE_END = re.compile(r"[。！？!?；;\n]")


@dataclass(frozen=True)
class Chunk:
    section_path: list[str]
    text: str


def markdown_sections(text: str) -> Iterator[tuple[list[str], str]]:
    headings: list[tuple[int, str]] = []
    lines: list[str] = []
    fence: str | None = None
    for line in text.split("\n"):
        marker = FENCE.match(line)
        if marker:
            token, rest = marker.groups()
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence) and not rest.strip():
                fence = None
            lines.append(line)
            continue
        heading = None if fence else HEADING.match(line)
        if heading is None:
            lines.append(line)
            continue
        yield [value for _, value in headings], "\n".join(lines)
        level = len(heading[1])
        while headings and headings[-1][0] >= level:
            headings.pop()
        label = re.sub(r"[ \t]+#+$", "", heading[2]).strip()
        headings.append((level, label))
        lines = []
    yield [value for _, value in headings], "\n".join(lines)


def paragraph_units(body: str) -> Iterator[str]:
    question: list[str] = []
    for paragraph in PARAGRAPH_BREAK.split(body.strip()):
        if QUESTION.match(paragraph.lstrip()):
            if question:
                yield "\n\n".join(question)
            question = [paragraph]
        elif question:
            question.append(paragraph)
        elif paragraph.strip():
            yield paragraph
    if question:
        yield "\n\n".join(question)


def split_long(unit: str) -> Iterator[str]:
    start = 0
    while len(unit) - start > CHUNK_MAX_CHARS:
        limit = start + CHUNK_MAX_CHARS
        minimum = start + CHUNK_MAX_CHARS // 2
        end = max((match.end() for match in SENTENCE_END.finditer(unit, minimum, limit)), default=limit)
        yield unit[start:end].strip()
        start = end - CHUNK_OVERLAP_CHARS
    if remaining := unit[start:].strip():
        yield remaining


def split_document(text: str, source_format: str) -> Iterator[Chunk]:
    sections = markdown_sections(text) if source_format == "md" else [([], text)]
    for path, body in sections:
        pending = ""
        for unit in paragraph_units(body):
            if pending and len(pending) + 2 + len(unit) > CHUNK_MAX_CHARS:
                yield Chunk(path, pending.strip())
                pending = ""
            if len(unit) > CHUNK_MAX_CHARS:
                yield from (Chunk(path, part) for part in split_long(unit) if part)
            else:
                pending = "\n\n".join(filter(None, (pending, unit)))
        if pending:
            yield Chunk(path, pending.strip())
