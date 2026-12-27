import os
from typing import Callable, List, Optional, Tuple

LANGUAGES: List[Tuple[List[str], Callable[[str, str], str]]] = []


def get_renderer(filename: str) -> Optional[Callable[[str, str], str]]:
    _, ext = os.path.splitext(filename)
    for extensions, renderer in LANGUAGES:
        if ext in extensions:
            return renderer
    return None


def can_render(filename):
    return get_renderer(filename) is not None


def render(filename, content=None, page_url="") -> str:
    """Render markup to HTML. In-page links ("#usage") are prefixed with `page_url`."""
    if content is None:
        with open(filename) as f:
            content = f.read()

    renderer = get_renderer(filename)
    assert renderer is not None, f"No renderer for {filename}"
    return renderer(content, page_url)


def _load_markdown() -> None:
    try:
        import markdown
        from markdown.treeprocessors import Treeprocessor
    except ImportError:
        return

    class PageLinks(Treeprocessor):
        def __init__(self, page_url):
            self.page_url = page_url

        def run(self, root):
            for link in root.iter("a"):
                if link.get("href", "").startswith("#"):
                    link.set("href", self.page_url + link.get("href"))

    def render_markdown(content, page_url):
        md = markdown.Markdown(extensions=["toc", "extra"])
        # Lowest priority, to run after the table of contents has been added
        md.treeprocessors.register(PageLinks(page_url), "page_links", -1)
        return md.convert(content)

    LANGUAGES.append(([".md", ".mkdn", ".mdwn", ".markdown"], render_markdown))


def _load_restructured_text() -> None:
    try:
        from docutils.core import publish_parts
        from docutils.writers.html4css1 import HTMLTranslator, Writer
    except ImportError:
        return

    def render_rest(content, page_url):
        class PageLinksTranslator(HTMLTranslator):
            def starttag(self, node, tagname, *args, **attributes):
                if attributes.get("href", "").startswith("#"):
                    attributes["href"] = page_url + attributes["href"]
                return super().starttag(node, tagname, *args, **attributes)

        writer = Writer()
        writer.translator_class = PageLinksTranslator
        # start by h2 and ignore invalid directives and so on
        # (most likely from Sphinx)
        settings = {"initial_header_level": 2, "report_level": 0}
        return publish_parts(content, writer=writer, settings_overrides=settings).get(
            "html_body"
        )

    LANGUAGES.append(([".rst", ".rest"], render_rest))


for loader in [_load_markdown, _load_restructured_text]:
    loader()
