"""Render the agent's Markdown document into navigable, commentable units.

Every source line the human can point at becomes one *unit*: a paragraph line,
heading, list item, table row, quote line, code line, or a whole ``svg`` diagram.
Units carry their 1-based source line, so a comment anchors to the source the
agent edits, and a quote of the unit text lets the anchor follow later revisions.
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
from dataclasses import dataclass, field
from collections.abc import Callable
from pathlib import Path

from latex import END, SUB, SUP, to_mathml, to_text

FIGURE = re.compile(r'<figure class="u u-(?:widget|diagram)" data-u="(\d+)".*?</figure>', re.S)
#: A file holding one Mermaid diagram and nothing else.
MERMAID_SUFFIXES = (".mmd", ".mermaid")
WIDGET_SRC = re.compile(r'<iframe src="/widget/([0-9a-f]+)"')
WIDGET_LANGS = ("widget", "interactive", "html", "scene")
FENCE = re.compile(r"^(```+|~~~+)\s*([\w+-]*)(?:\s+(.*?))?\s*$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")

SVG_DROP = re.compile(r"<(script|iframe|object|embed|style)\b.*?</\1\s*>|<(script|iframe|object|embed)\b[^>]*/?>", re.I | re.S)
SVG_EVENT = re.compile(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
SVG_JS_URL = re.compile(r"(href\s*=\s*[\"']?)\s*javascript:[^\"'\s>]*", re.I)
SVG_TEXT = re.compile(r"<text\b[^>]*>(.*?)</text\s*>", re.I | re.S)
DISPLAY_MATH = re.compile(r"\$\$(.+?)\$\$")
INLINE_MATH = re.compile(r"(?<![\\\w$])\$(?=\S)((?:\\.|[^$\\])+?)(?<=\S)\$(?![\w$])")
#: Strings in a scene, after its comments, where an apostrophe opens nothing; `${…}` is code, not maths.
SCENE_STRING = re.compile(r'''//[^\n]*|/\*.*?\*/|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)''', re.S)
TEMPLATE_CODE = re.compile(r"(\$\{[^{}]*\})")
LABEL = re.compile(r"data-label\s*=\s*(\"([^\"]*)\"|'([^']*)')")
SOURCE_REF = re.compile(r"\[\^([1-9]\d*)\]")
SOURCE_DEF = re.compile(r"^\[\^([1-9]\d*)\]:\s*(.+)$")
#: Trailing Markdown comment naming the models that wrote a saved document; other renderers hide it.
AUTHORS = re.compile(r"\n*^\[//\]: # \(authors: ([^()\n]*)\)\s*\Z", re.M)
CLAIM = re.compile(r"\[!(verified|derived|assumed)\]")
#: An image alone on its line, optionally followed by citations and claim badges.
IMAGE = re.compile(r"^!\[(.*?)\]\((?:<([^>]+)>|([^)\s]+))\)\s*((?:\[[!^][^\]]+\]\s*)*)$")
IMAGE_SRC = re.compile(r'<img src="/image/([0-9a-f]+)"')
IMAGE_TYPES = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif"),
               (b"\xff\xd8\xff", "image/jpeg"))
MAX_IMAGE = 32 * 1024 * 1024


@dataclass
class Unit:
    line: int
    kind: str
    text: str
    labels: list[str] | None = field(default_factory=list)  # None: the page names the parts, as in Mermaid
    content: str = ""  # selectable text: the unit text, or a diagram's SVG <text> labels

    def __post_init__(self) -> None:
        self.content = self.content or self.text

    def as_dict(self) -> dict:
        data = {"line": self.line, "kind": self.kind, "text": self.text}
        if self.labels:
            data["labels"] = self.labels
        return data


@dataclass
class Rendered:
    title: str
    html: str
    units: list[Unit]
    widgets: dict[str, str] = field(default_factory=dict)  # key -> agent-authored HTML, served sandboxed
    images: dict[str, tuple[str, bytes]] = field(default_factory=dict)  # key -> media type and content
    files: dict[Path, int] = field(default_factory=dict)  # image file -> its mtime when read


def inline(text: str, cite: Callable[[str], str] | None = None,
           claim: Callable[[str, list[str]], str] | None = None) -> str:
    """Escape *text* and apply code, math, strong, emphasis and link spans."""
    codes: list[str] = []

    def keep(markup: str) -> str:
        codes.append(markup)
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{html.escape(m.group(1))}</code>"), text)
    text = DISPLAY_MATH.sub(lambda m: keep(to_mathml(m.group(1), display=True)), text)
    text = INLINE_MATH.sub(lambda m: keep(to_mathml(m.group(1))), text)
    if claim:
        refs = SOURCE_REF.findall(text)
        text = CLAIM.sub(lambda m: keep(claim(m.group(1), refs)), text)
    if cite:
        text = SOURCE_REF.sub(lambda m: keep(cite(m.group(1))), text)
    text = text.replace("\\$", "$")
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\*)|(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)",
                  lambda m: f"<em>{m.group(1) or m.group(2)}</em>", text)

    def link(match: re.Match) -> str:
        label, url = match.group(1), html.unescape(match.group(2)).strip()
        if not re.match(r"^(https?://|#)", url):
            return label
        return f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)





def figure_math(text: str) -> str:
    """Put each `$…$` in a figure's text on one line, since a drawing cannot hold MathML."""
    # Authors double the backslash as they would in a scene's string; one line has no use for LaTeX's `\\` break.
    def swap(match: re.Match) -> str:
        return to_text(match.group(1).replace("\\\\", "\\"))
    return INLINE_MATH.sub(swap, DISPLAY_MATH.sub(swap, text))


def scene_math(source: str) -> str:
    """`figure_math` inside a scene's strings, where a backslash is normally doubled."""
    def string(match: re.Match) -> str:
        body = match.group(1)
        if not body or "$" not in body:
            return match.group(0)
        pieces = TEMPLATE_CODE.split(body) if body[0] == "`" else [body]
        return "".join(piece if piece.startswith("${") else convert(piece) for piece in pieces)

    def convert(piece: str) -> str:
        def swap(match: re.Match) -> str:
            text = to_text(match.group(1).replace("\\\\", "\\"))
            return re.sub(r"[\\\"'`]", lambda m: "\\" + m.group(0), text)
        return INLINE_MATH.sub(swap, DISPLAY_MATH.sub(swap, piece))

    return SCENE_STRING.sub(string, source)


def svg_math(source: str) -> str:
    """`figure_math` inside an SVG's `<text>`, drawn with `<tspan>`."""
    def spans(text: str) -> str:
        out, offset, script = [], 0.0, ""
        for run in re.split(f"([{SUB}{SUP}{END}])", text):
            if run in (SUB, SUP, END) and run:
                script = "" if run == END else run
            elif run:
                wanted = {SUB: 0.25, SUP: -0.38}.get(script, 0.0)
                size = ' style="font-size:.75em"' if script else ""
                shift = f' dy="{(wanted - offset) / (0.75 if script else 1):.3f}em"' if wanted != offset else ""
                out.append(f"<tspan{size}{shift}>{run}</tspan>" if size or shift else run)
                offset = wanted
        return "".join(out)

    def text(match: re.Match) -> str:
        start, end = match.start(1) - match.start(), match.end(1) - match.start()
        body = "".join(piece if piece.startswith("<") else spans(html.escape(figure_math(html.unescape(piece)), quote=False)) if "$" in piece else piece
                       for piece in re.split(r"(<[^>]*>)", match.group(1)))
        return match.group(0)[:start] + body + match.group(0)[end:]

    return SVG_TEXT.sub(text, source)


def plain(body_html: str) -> str:
    """Unit text for search and anchor quotes: the rendered text, spaces collapsed."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", body_html)).split())


def sanitize_svg(source: str) -> str:
    """Strip active content. The server's CSP is the primary defence; this is hygiene."""
    source = SVG_DROP.sub("", source)
    source = SVG_EVENT.sub("", source)
    return SVG_JS_URL.sub(r"\1#", source)


class _Builder:
    def __init__(self, lines: list[str], base: Path | None = None) -> None:
        self.lines = lines
        self.base = base or Path.cwd()
        self.images: dict[str, tuple[str, bytes]] = {}
        self.files: dict[Path, int] = {}
        self.out: list[str] = []
        self.units: list[Unit] = []
        self.widgets: dict[str, str] = {}
        self.sources: dict[str, tuple[int, str]] = {}
        self.citations: set[str] = set()
        self.sources_line = len(lines) + 1

    def cite(self, number: str) -> str:
        self.citations.add(number)
        return (f'<a class="source-ref" href="#source-{number}" data-source="{number}" '
                f'aria-label="Source {number}"></a>')

    def inline(self, text: str, attached: list[str] | None = None) -> str:
        return inline(text, self.cite, lambda status, refs: self.claim(status, refs + (attached or [])))

    def claim(self, status: str, refs: list[str]) -> str:
        missing = status == "verified" and not any(number in self.sources for number in refs)
        warning = ' data-missing="true"' if missing else ""
        label = status + (": citation required" if missing else "")
        return (f'<span class="claim-status" data-claim="{status}"{warning} '
                f'role="note" aria-label="{label}" title="{label}"></span>')

    def bibliography(self) -> None:
        if not self.sources and not self.citations:
            return
        self.out.append(self.unit(self.sources_line, "heading", "Sources", "h2", ' id="sources"'))
        self.out.append('<ol class="sources-list">')
        for number in sorted(self.sources.keys() | self.citations, key=int):
            line, text = self.sources.get(number, (self.sources_line, "**Missing source:** no listing was provided."))
            badge = (f'<span class="source-number" data-source="{number}" '
                     f'aria-label="Source {number}"></span>')
            missing = ' data-missing="true"' if number not in self.sources else ""
            self.out.append(self.unit(line, "source", badge + inline(text), "li",
                                      f' id="source-{number}" data-source-id="{number}"{missing}'))
        self.out.append("</ol>")

    def unit(self, line: int, kind: str, body: str, tag: str = "span", attrs: str = "",
             labels: list[str] | None = (), text: str | None = None, content: str = "") -> str:
        index = len(self.units)
        self.units.append(Unit(line, kind, text if text is not None else plain(body),
                               None if labels is None else list(labels), content))
        return f'<{tag} class="u u-{kind}" data-u="{index}" data-line="{line}"{attrs}>{body}</{tag}>'

    def mermaid(self, line: int, source: str, caption: str = "", marks: str = "") -> str:
        """A diagram the page draws, so it alone knows the names of the parts."""
        shown = f"<figcaption>{html.escape(caption)}{marks}</figcaption>" if caption or marks else ""
        return self.unit(line, "diagram", f'<pre class="mermaid-source" hidden>{html.escape(figure_math(source))}</pre>{shown}',
                         "figure", ' data-mermaid="pending"', None, f"[mermaid] {caption or 'diagram'}")


    def image(self, line: int, match: re.Match) -> str:
        """A local image, embedded by content so a changed file changes the page."""
        caption, target, info = match[1].strip(), match[2] or match[3], match[4]
        if re.match(r"[a-z][a-z0-9+.-]+:", target, re.I):
            raise ValueError(f"image on line {line} must be a local file, not {target}")
        path = (self.base / Path(target).expanduser()).resolve()
        try:
            mtime, data = path.stat().st_mtime_ns, path.read_bytes()
        except OSError as exc:
            raise ValueError(f"image on line {line} cannot be read: {path} ({exc.strerror})") from None
        kind = next((kind for magic, kind in IMAGE_TYPES if data.startswith(magic)), None)
        if not kind:
            raise ValueError(f"image on line {line} is not a PNG, GIF or JPEG file: {path}")
        if len(data) > MAX_IMAGE:
            raise ValueError(f"image on line {line} is over {MAX_IMAGE >> 20} MB: {path}")
        key = hashlib.sha256(data).hexdigest()[:32]
        self.images[key] = (kind, data)
        self.files[path] = mtime
        # The size, known up front, keeps the page from jumping while the image loads.
        size = {"image/png": lambda: (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")),
                "image/gif": lambda: (int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little"))}.get(kind)
        dimensions = ' width="{}" height="{}"'.format(*size()) if size else ""
        refs = SOURCE_REF.findall(info)
        marks = "".join(self.claim(status, refs) for status in CLAIM.findall(info)) + "".join(map(self.cite, refs))
        shown = f"<figcaption>{html.escape(caption)}{marks}</figcaption>" if caption or marks else ""
        return self.unit(line, "diagram", f'<img src="/image/{key}" alt="{html.escape(caption)}"{dimensions} draggable="false">{shown}',
                         "figure", text=f"[image] {caption or path.name}")


def split_authors(source: str) -> tuple[str, list[str]]:
    """Separate the document from its trailing authors comment."""
    found = AUTHORS.search(source)
    if not found:
        return source, []
    return source[:found.start()] + "\n", [name for name in re.split(r"\s*,\s*", found[1].strip()) if name]


def render_file(path: Path, source: str) -> Rendered:
    """Render a document by its type: one Mermaid diagram, or Markdown."""
    if path.suffix.lower() not in MERMAID_SUFFIXES:
        return render(source, path.parent)
    b = _Builder([])
    return Rendered(path.name, b.mermaid(1, source), b.units)


RAW_MATH = re.compile(r"\$(?=[^$\s])[^$\n]*?(?:[_^]\{|\\[A-Za-z])[^$\n]*?(?<=\S)\$")


def raw_math(source: str) -> list[str]:
    """Name LaTeX that prints as typed because it sits in inline code or a plain code block."""
    found, marker, plain, start = [], "", False, 0
    for number, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if marker:
            if stripped.startswith(marker):
                marker = ""
            elif plain and (hit := RAW_MATH.search(line)):
                found.append(f"line {number}: {hit.group()} prints as typed inside the code block opened on line {start}; "
                             "write it as text, a ```math block, or a ```scene block if it describes something that moves")
                plain = False
        elif fence := FENCE.match(stripped):
            marker, start = fence.group(1), number
            plain = fence.group(2).lower() in ("", "text", "txt", "plain", "plaintext")
        else:
            found += [f"line {number}: {hit.group()} prints as typed inside `code`; remove the backticks"
                      for code in re.findall(r"`([^`]+)`", line) if (hit := RAW_MATH.search(code))]
    return found


PROMISE = re.compile(r"^#+\s.*\b(?:animat(?:ed|ion|ions)|scene)\b", re.IGNORECASE)
MOVES = re.compile(r"^\s*(?:`{3,}|~{3,})(?:scene|widget)\b|<animate|<set\b|!\[.*\.gif\b", re.IGNORECASE | re.MULTILINE)


def missing_animation(source: str) -> list[str]:
    """Name a heading that promises an animation on a page where nothing moves."""
    if MOVES.search(source):
        return []
    marker = ""
    for number, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if marker:
            marker = "" if stripped.startswith(marker) else marker
        elif fence := FENCE.match(stripped):
            marker = fence.group(1)
        elif PROMISE.match(stripped):
            return [f"line {number}: \"{stripped.lstrip('# ')}\" promises an animation, but nothing on this page moves; "
                    f"write a ```scene block, starting from an example in {Path(__file__).resolve().parents[1] / 'references' / 'scene.md'}"]
    return []


def render(source: str, base: Path | None = None) -> Rendered:
    """Render the supported Markdown subset to HTML plus its ordered unit list.

    Image paths are relative to *base*, the document's directory.
    """
    source = split_authors(source.replace("\r\n", "\n").replace("\r", "\n"))[0]
    lines = source.split("\n")
    b = _Builder(lines, base)
    # Collect definitions outside literal blocks before rendering references.
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        fence = FENCE.match(stripped)
        if fence:
            marker = fence.group(1)
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(marker[0] * len(marker)):
                i += 1
        elif stripped.startswith("$$"):
            body = stripped[2:]
            while not body.rstrip().endswith("$$") and i + 1 < len(lines):
                i += 1
                body += "\n" + lines[i]
        elif definition := SOURCE_DEF.match(stripped):
            key, text = definition.groups()
            if key in b.sources:
                raise ValueError(f"duplicate source definition [^{key}] on line {i + 1}")
            b.sources[key] = (i + 1, text)
        i += 1
    title = ""
    i = 0
    while i < len(lines):
        raw = lines[i]
        number = i + 1
        stripped = raw.strip()
        if not stripped:
            i += 1
            continue
        definition = SOURCE_DEF.match(stripped)
        if definition:
            i += 1
            continue
        fence = FENCE.match(stripped)
        if fence:
            marker, lang, info = fence.group(1), fence.group(2).lower(), (fence.group(3) or "").strip()
            badges = "".join(b.claim(status, SOURCE_REF.findall(info)) for status in CLAIM.findall(info))
            info = CLAIM.sub("", info).strip()
            body: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(marker[0] * len(marker)):
                body.append(lines[i])
                i += 1
            i += 1
            if lang in ("math", "latex", "tex"):
                tex = "\n".join(body).strip()
                refs = "".join(b.cite(n) for n in SOURCE_REF.findall(info))
                b.out.append(b.unit(number, "math", to_mathml(tex, display=True) + badges + refs, "div"))
            elif lang == "mermaid":
                refs = "".join(b.cite(n) for n in SOURCE_REF.findall(info))
                b.out.append(b.mermaid(number, "\n".join(body), SOURCE_REF.sub("", info).strip(), badges + refs))
            elif lang in WIDGET_LANGS:
                source = "\n".join(body)
                if lang == "scene":
                    spec = scene_math(source).rstrip().rstrip(";")
                    call = spec.lstrip().startswith("dm.scene(")
                    source = f"<script>\n{spec}\n</script>" if call else f"<script>dm.scene(\n{spec}\n)</script>"
                key = hashlib.sha256(source.encode()).hexdigest()[:16]
                b.widgets[key] = source
                caption_text = SOURCE_REF.sub("", info).strip()
                kind = "scene" if lang == "scene" else "widget"
                name = html.escape(caption_text or "interactive")
                frame = (f'<iframe src="/widget/{key}" sandbox="allow-scripts" aria-label="{name}" '
                         f'referrerpolicy="no-referrer"></iframe>')
                refs = "".join(b.cite(n) for n in SOURCE_REF.findall(info))
                caption = f"<figcaption>{name}{badges}{refs}</figcaption>" if info or badges else ""
                b.out.append(b.unit(number, "widget", frame + caption, "figure", text=f"[{kind}] {caption_text or 'interactive'}"))
            elif lang == "svg":
                svg = svg_math(sanitize_svg("\n".join(body)))
                labels = [html.unescape(m.group(2) if m.group(2) is not None else m.group(3))
                          for m in LABEL.finditer(svg)]
                caption = next((lbl for lbl in labels if lbl), "diagram")
                refs = "".join(b.cite(n) for n in SOURCE_REF.findall(info))
                if refs or badges:
                    svg += f'<figcaption class="diagram-sources">{badges}{refs}</figcaption>'
                b.out.append(b.unit(number, "diagram", svg, "figure", labels=labels,
                                    text=f"[diagram] {caption}",
                                    content=" ".join(plain(t) for t in SVG_TEXT.findall(svg))))
            else:
                rows = [b.unit(number + 1 + k, "code", html.escape(text) or " ", text=text)
                        for k, text in enumerate(body)]
                cls = f' data-lang="{html.escape(lang)}"' if lang else ""
                b.out.append(f"<pre{cls}><code>{''.join(rows)}</code></pre>")
            continue
        heading = HEADING.match(stripped)
        if heading:
            level, text = len(heading.group(1)), heading.group(2)
            if level == 2 and text.casefold() == "sources" and (b.sources or b.citations):
                b.sources_line = number
                i += 1
                continue
            if level == 1 and not title:
                title = plain(inline(text))
            b.out.append(b.unit(number, "heading", b.inline(text), f"h{level}"))
            i += 1
            continue
        if stripped.startswith("$$"):
            i = _display_math(lines, i, b)
            continue
        if image := IMAGE.match(stripped):
            b.out.append(b.image(number, image))
            i += 1
            continue
        if RULE.match(stripped):
            b.out.append("<hr>")
            i += 1
            continue
        if stripped.startswith(">"):
            quote: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                text = re.sub(r"^\s*>\s?", "", lines[i])
                if text.strip():
                    quote.append(b.unit(i + 1, "quote", b.inline(text)))
                i += 1
            b.out.append(f"<blockquote>{''.join(quote)}</blockquote>")
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1]):
            i = _table(lines, i, b)
            continue
        if ITEM.match(raw):
            i = _list(lines, i, b)
            continue
        para: list[str] = []
        while i < len(lines) and lines[i].strip() and not _block_start(lines, i):
            text = lines[i].strip()
            para.append(b.unit(i + 1, "text", b.inline(text)))
            i += 1
        b.out.append(f"<p>{' '.join(para)}</p>")
    b.bibliography()
    return Rendered(title, "\n".join(b.out), b.units, b.widgets, b.images, b.files)


def figures(rendered: Rendered) -> list[tuple[Unit, str]]:
    """Each diagram, widget and scene with its rendered markup, in document order."""
    return [(rendered.units[int(m.group(1))], m.group(0)) for m in FIGURE.finditer(rendered.html)]


def embed_images(rendered: Rendered, markup: str) -> str:
    """*markup* with its images inlined, for a renderer that has no server."""
    def inlined(match: re.Match) -> str:
        kind, data = rendered.images[match[1]]
        return f'<img src="data:{kind};base64,{base64.b64encode(data).decode()}"'
    return IMAGE_SRC.sub(inlined, markup)


def _block_start(lines: list[str], i: int) -> bool:
    s = lines[i].strip()
    return bool(FENCE.match(s) or HEADING.match(s) or IMAGE.match(s) or s.startswith("$$") or RULE.match(s) or s.startswith(">")
                or ITEM.match(lines[i]) or SOURCE_DEF.match(s))


def _display_math(lines: list[str], i: int, b: _Builder) -> int:
    """A ``$$ … $$`` block, on one line or spanning several; the unit is its first line."""
    start, body = i, lines[i].strip()[2:]
    while not body.rstrip().endswith("$$") and i + 1 < len(lines):
        i += 1
        body += "\n" + lines[i]
    tex = body.strip().removesuffix("$$").strip()
    b.out.append(b.unit(start + 1, "math", to_mathml(tex, display=True), "div"))
    return i + 1


def _cells(row: str) -> list[str]:
    row = row.strip().strip("|")
    return [cell.strip() for cell in row.split("|")]


def _table(lines: list[str], i: int, b: _Builder) -> int:
    def cells_html(cells: list[str], tag: str) -> str:
        refs: list[str] = []
        for cell in cells:
            inline(cell, lambda number: refs.append(number) or "")
        return "".join(f"<{tag}>{b.inline(cell, refs)}</{tag}>" for cell in cells)

    head = _cells(lines[i])
    rows = [b.unit(i + 1, "row", cells_html(head, "th"), "tr",
                   text=" | ".join(plain(b.inline(c)) for c in head))]
    i += 2
    while i < len(lines) and lines[i].strip().startswith("|"):
        cells = _cells(lines[i])
        rows.append(b.unit(i + 1, "row", cells_html(cells, "td"), "tr",
                           text=" | ".join(plain(b.inline(c)) for c in cells)))
        i += 1
    b.out.append(f"<table>{''.join(rows)}</table>")
    return i


def _list(lines: list[str], i: int, b: _Builder) -> int:
    stack: list[tuple[int, str]] = []
    parts: list[str] = []
    while i < len(lines):
        match = ITEM.match(lines[i])
        if not match:
            break
        indent, marker, text = len(match.group(1).expandtabs(4)), match.group(2), match.group(3)
        tag = "ul" if marker in "-*+" else "ol"
        number = i + 1
        i += 1
        while (i < len(lines) and lines[i].strip() and not ITEM.match(lines[i])
               and not _block_start(lines, i) and lines[i].startswith(" ")):
            text += " " + lines[i].strip()
            i += 1
        while stack and stack[-1][0] > indent:
            parts.append(f"</li></{stack.pop()[1]}>")
        if stack and stack[-1][0] == indent:
            parts.append("</li>")
            if stack[-1][1] != tag:
                parts.append(f"</{stack.pop()[1]}><{tag}>")
                stack.append((indent, tag))
        else:
            parts.append(f"<{tag}>")
            stack.append((indent, tag))
        parts.append("<li>" + b.unit(number, "item", b.inline(text)))
        if i < len(lines) and not lines[i].strip() and i + 1 < len(lines) and ITEM.match(lines[i + 1]):
            i += 1
    while stack:
        parts.append(f"</li></{stack.pop()[1]}>")
    b.out.append("".join(parts))
    return i


def relocate(anchor: dict, units: list[Unit]) -> dict:
    """Move *anchor* to where its quoted units now live, or mark it outdated.

    Text still at its line stays put; otherwise a unique exact match of the quoted
    unit sequence wins. Ambiguous or missing
    quotes stay readable but detached rather than being guessed into place.
    """
    quote = anchor.get("quote") or []
    if not quote:
        return {**anchor, "outdated": False}
    texts = [unit.text for unit in units]
    here = next((k for k, unit in enumerate(units) if unit.line == anchor["start"]), None)
    unmoved = here is not None and texts[here:here + len(quote)] == quote
    hits = [here] if unmoved else [k for k in range(len(texts) - len(quote) + 1) if texts[k:k + len(quote)] == quote]
    if len(hits) != 1:
        return {**anchor, "outdated": True}
    start = hits[0]
    element = anchor.get("element")
    labels = units[start].labels
    if element and labels is not None and element not in labels:
        return {**anchor, "outdated": True}
    return {**anchor, "start": units[start].line, "end": units[start + len(quote) - 1].line, "outdated": False}
