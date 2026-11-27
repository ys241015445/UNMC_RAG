from app.llm.generator import SYSTEM_PROMPT
from app.rag.links import collapse_duplicate_links, page_link_key


def test_page_link_key_ignores_fragment_and_trailing_slash() -> None:
    first = page_link_key("https://Example.edu/grad/#chunk-1")
    second = page_link_key("https://example.edu/grad#chunk-2")

    assert first == second
    assert page_link_key("page 12") is None


def test_default_prompt_replies_in_english_only() -> None:
    assert "Reply in English only" in SYSTEM_PROMPT
    assert "same language" not in SYSTEM_PROMPT


def test_collapse_duplicate_links_keeps_the_first_page_once() -> None:
    text = (
        "See [Graduation](https://example.edu/grad#chunk-1).\n"
        "- https://example.edu/grad#chunk-2\n"
        "Shuttle: https://example.edu/shuttle."
    )

    collapsed = collapse_duplicate_links(text)

    assert collapsed.count("https://example.edu/grad") == 1
    assert "chunk-2" not in collapsed
    assert "https://example.edu/shuttle" in collapsed
    assert "- https://example.edu/grad" not in collapsed
