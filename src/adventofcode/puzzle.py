"""Turn a puzzle description's HTML into Markdown or styled terminal text, keeping what the formatting says.

The highlighted (<em>) parts of a puzzle often matter: in 2024 day 3 they mark which parts of the example are real
instructions. Puzzles only use a few tags: headings, paragraphs, lists, links, <em>, <code> and <pre>.
"""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, NavigableString, Tag
from rich.console import Group
from rich.text import Text

AOC_URL = "https://adventofcode.com"


def _article(html: str) -> Tag:
    soup = BeautifulSoup(html, features="html.parser")
    return soup.find("article") or soup


def _blocks(article: Tag) -> list[Tag]:
    return [child for child in article.children if isinstance(child, Tag)]


# --- Plain text -------------------------------------------------------------------------------------------------------


def to_text(html: str) -> str:
    """A puzzle description as plain text, with a blank line between paragraphs, examples and lists."""
    parts = []
    for block in _blocks(_article(html)):
        match block.name:
            case "ul" | "ol":
                parts.append("\n".join(f"- {li.get_text().strip()}" for li in block.find_all("li", recursive=False)))
            case "pre":
                parts.append(block.get_text().rstrip("\n"))
            case _:
                parts.append(block.get_text().strip())
    return "\n\n".join(part for part in parts if part) + "\n"


# --- Markdown ---------------------------------------------------------------------------------------------------------


def _escape(text: str) -> str:
    return re.sub(r"([\\`*_\[\]])", r"\\\1", text)


def _code_span(text: str) -> str:
    fence = "``" if "`" in text else "`"
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _bold(inner: str) -> str:
    # Markdown emphasis can't start or end with a space: keep the spaces outside the markers.
    stripped = inner.strip()
    if not stripped:
        return inner
    return f"{inner[: len(inner) - len(inner.lstrip())]}**{stripped}**{inner[len(inner.rstrip()) :]}"


def _md_inline(node: Tag | NavigableString) -> str:
    if isinstance(node, NavigableString):
        return _escape(re.sub(r"\s+", " ", str(node)))
    inner = "".join(_md_inline(child) for child in node.children)
    match node.name:
        case "em":
            return _bold(inner)
        case "code":
            if node.find("em") is None:
                return _code_span(node.get_text())
            if all(isinstance(c, Tag) and c.name == "em" for c in node.children if str(c).strip()):
                return f"**{_code_span(node.get_text())}**"  # The whole code is highlighted
            return str(node)  # Partly highlighted: Markdown can't show that in a code span, HTML can
        case "a":
            return f"[{inner}]({urljoin(AOC_URL, node.get('href', ''))})"
        case _:  # span (its title is a hover-only easter egg), and anything new
            return inner


def to_markdown(html: str) -> str:
    """A puzzle description as Markdown. Highlights become bold; highlighted code blocks stay HTML to keep them."""
    parts = []
    for block in _blocks(_article(html)):
        match block.name:
            case "h2":
                parts.append(f"## {block.get_text().strip()}")
            case "ul" | "ol":
                items = block.find_all("li", recursive=False)
                parts.append("\n".join(f"- {_md_inline(li).strip()}" for li in items))
            case "pre":
                if block.find("em") is not None:
                    parts.append(str(block))
                else:
                    text = block.get_text().rstrip("\n")
                    fence = "````" if "```" in text else "```"
                    parts.append(f"{fence}\n{text}\n{fence}")
            case _:
                parts.append(_md_inline(block).strip())
    return "\n\n".join(part for part in parts if part) + "\n"


# --- Terminal ---------------------------------------------------------------------------------------------------------

STYLES = {
    "h2": "bold",
    "em": "bold bright_white",
    "star": "bold yellow",
    "code": "cyan",
    "a": "underline",
}


def _rich_inline(node: Tag | NavigableString, text: Text, *, in_pre: bool = False) -> None:
    if isinstance(node, NavigableString):
        text.append(str(node) if in_pre else re.sub(r"\s+", " ", str(node)))
        return
    start = len(text)
    for child in node.children:
        _rich_inline(child, text, in_pre=in_pre)
    match node.name:
        case "em":
            text.stylize(STYLES["star"] if "star" in (node.get("class") or []) else STYLES["em"], start, len(text))
        case "code" if not in_pre:
            # Underneath the highlights inside it, so they keep their own color
            text.stylize_before(STYLES["code"], start, len(text))
        case "a":
            text.stylize(f"{STYLES['a']} link {urljoin(AOC_URL, node.get('href', ''))}", start, len(text))


def to_rich(html: str) -> Group:
    """A puzzle description styled for the terminal: highlights in bold white, code in cyan, examples unwrapped."""
    renderables: list[Text] = []
    for block in _blocks(_article(html)):
        text = Text()
        match block.name:
            case "h2":
                text.append(block.get_text().strip(), style=STYLES["h2"])
            case "ul" | "ol":
                for i, li in enumerate(block.find_all("li", recursive=False)):
                    if i:
                        text.append("\n")
                    text.append("  • ")
                    _rich_inline(li, text)
            case "pre":
                _rich_inline(block, text, in_pre=True)
                text.rstrip()
                text.stylize_before(STYLES["code"])
                # Indent the example so it stands apart from the prose
                text = Text("\n").join(Text("  ") + line for line in text.split("\n"))
                text.no_wrap = True
            case _:
                _rich_inline(block, text)
        text.rstrip()
        if text.plain.strip():
            renderables.extend([text, Text()])
    return Group(*renderables[:-1])
