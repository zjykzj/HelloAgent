"""终端 Markdown 渲染单测：结构转换、表格对齐、流式分段与颜色降级。"""
from helloagent.cli.markdown import StreamingMarkdownRenderer


def render(text: str, *, color: bool = False) -> str:
    renderer = StreamingMarkdownRenderer(color=color)
    return renderer.feed(text) + renderer.flush()


def test_headings_bold_inline_code_and_lists():
    output = render(
        "# 标题\n"
        "正文 **粗体** 与 `inline`\n"
        "- 第一项\n"
        "  - 子项\n"
        "1. 有序项\n"
    )

    assert "标题\n" in output
    assert "**" not in output
    assert "`" not in output
    assert "正文 粗体 与 inline\n" in output
    assert "• 第一项\n" in output
    assert "  • 子项\n" in output
    assert "1. 有序项\n" in output


def test_fenced_code_block_hides_fences_and_keeps_content():
    output = render("```python\nprint('hi')\n```\n")

    assert "```" not in output
    assert "print('hi')\n" in output


def test_unclosed_code_block_is_flushed():
    renderer = StreamingMarkdownRenderer(color=False)
    output = renderer.feed("```\ncode") + renderer.flush()
    assert "code\n" in output


def _display_width(text: str) -> int:
    import unicodedata

    return sum(
        0
        if unicodedata.combining(char)
        else 2
        if unicodedata.east_asian_width(char) in {"W", "F"}
        else 1
        for char in text
    )


def test_table_rendering_aligns_display_width():
    output = render(
        "| 名称 | Value |\n"
        "| --- | --- |\n"
        "| 中文 | 1 |\n"
        "| a | 22 |\n"
        "\n"
    )

    lines = output.splitlines()
    assert lines == [
        "┌──────┬───────┐",
        "│ 名称 │ Value │",
        "├──────┼───────┤",
        "│ 中文 │ 1     │",
        "│ a    │ 22    │",
        "└──────┴───────┘",
        "",
    ]


def test_table_buffered_until_block_ends_during_streaming():
    renderer = StreamingMarkdownRenderer(color=False)
    assert renderer.feed("| a | b |\n") == ""
    assert renderer.feed("| --- | --- |\n") == ""
    assert renderer.feed("| 1 | 2 |\n") == ""
    output = renderer.feed("\n") + renderer.flush()
    assert "a │ b" in output
    assert "1 │ 2" in output


def test_streaming_split_inline_markup():
    renderer = StreamingMarkdownRenderer(color=False)
    pieces = ["**bo", "ld** and `co", "de`\n"]
    output = "".join(renderer.feed(piece) for piece in pieces)
    output += renderer.flush()

    assert output == "bold and code\n"


def test_empty_and_plain_lines_preserved():
    assert render("line1\n\nline2") == "line1\n\nline2\n"


def test_color_styles_added_only_when_enabled():
    markdown = "# 标题\n**粗体** `code`\n"
    plain = render(markdown, color=False)
    colored = render(markdown, color=True)

    assert "\x1b[" not in plain
    assert "\x1b[" in colored
    assert "标题" in colored
    assert "粗体" in colored
    assert "code" in colored


def test_table_alignment_ignores_inline_markup_in_cells():
    output = render(
        "| 项目 | 数量 |\n"
        "| --- | --- |\n"
        "| **合计** | **114** |\n"
        "| `a` | 2 |\n"
    )
    lines = output.splitlines()
    assert "**" not in output
    assert "`" not in output
    widths = {_display_width(line) for line in lines if line}
    assert len(widths) == 1
    assert lines[1] == "│ 项目 │ 数量 │"
    assert lines[3] == "│ 合计 │ 114  │"
    assert lines[4] == "│ a    │ 2    │"

    colored = render(
        "| 项目 | 数量 |\n"
        "| --- | --- |\n"
        "| **合计** | `114` |\n",
        color=True,
    )
    import re

    plain_lines = [
        re.sub(r"\x1b\[[0-9;]*m", "", line)
        for line in colored.splitlines()
    ]
    assert len({_display_width(line) for line in plain_lines if line}) == 1
