#!/usr/bin/env python3
"""Rendering, sanitising and anchor-relocation contracts for presentation."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import document  # noqa: E402

SOURCE = """# Title

First sentence.
Second **bold** sentence.

```svg
<svg onload="alert(1)"><script>alert(2)</script><g data-label="client"><rect/></g><a href="javascript:x()">x</a></svg>
```

- item one
  continued
  - nested
1. ordered

```py
a = 1
b = 2
```
"""


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.rendered = document.render(SOURCE)
        self.units = {u.line: u for u in self.rendered.units}

    def test_each_source_line_is_a_unit(self):
        self.assertEqual(self.rendered.title, "Title")
        self.assertEqual(self.units[3].text, "First sentence.")
        self.assertEqual(self.units[4].text, "Second bold sentence.")
        self.assertEqual((self.units[10].kind, self.units[10].text), ("item", "item one continued"))
        self.assertEqual(self.units[12].text, "nested")
        self.assertEqual([self.units[16].text, self.units[17].text], ["a = 1", "b = 2"])

    def test_svg_is_one_unit_with_labels_and_no_active_content(self):
        diagram = self.units[6]
        self.assertEqual((diagram.kind, diagram.labels), ("diagram", ["client"]))
        for bad in ("onload", "<script", "alert(2)", "javascript:"):
            self.assertNotIn(bad, self.rendered.html)

    def test_markup_is_escaped(self):
        html = document.render("<img src=x onerror=alert(1)> [x](javascript:alert(1))").html
        self.assertNotIn("<img", html)
        self.assertNotIn("javascript:", html)

    def test_unit_text_keeps_literal_characters(self):
        units = document.render("Use `user_id` and x * y & **z**.\n\n```svg\n<g data-label=\"R&amp;D\"/>\n```").units
        self.assertEqual(units[0].text, "Use user_id and x * y & z.")
        self.assertEqual(units[1].labels, ["R&D"])


    def test_math_renders_as_mathml(self):
        units = document.render("Ohm: $V = IR$, not $5 or \\$x\\$.\n\n$$\n\\frac{a}{b}\n$$\n\n```math\n\\alpha\n```").units
        html = document.render("Ohm: $V = IR$.").html
        self.assertIn("<math><mrow><mi>V</mi><mo>=</mo><mi>I</mi><mi>R</mi></mrow></math>", html)
        self.assertEqual(units[0].text, "Ohm: V=IR, not $5 or $x$.")
        self.assertEqual([(u.line, u.kind, u.text) for u in units[1:]], [(3, "math", "ab"), (7, "math", "α")])

    def test_unknown_latex_is_visible_not_fatal(self):
        html = document.render("$$\\nosuch{x} \\frac{1}$$").html
        self.assertIn("<merror><mtext>\\nosuch</mtext></merror>", html)
        self.assertIn("<mfrac><mn>1</mn><mrow></mrow></mfrac>", html)

    def test_message_renders_markdown_and_escapes(self):
        html = document.message_html("**Bold** and *em* with `x<y`, $V^2$\n\n- one\n- two\n\n```\n<b>raw</b>\n```\n$$\n\\frac{1}{2}\n$$")
        self.assertIn("<p><strong>Bold</strong> and <em>em</em> with <code>x&lt;y</code>, <math", html)
        self.assertIn("<ul><li>one</li><li>two</li></ul>", html)
        self.assertIn("<pre><code>&lt;b&gt;raw&lt;/b&gt;</code></pre>", html)
        self.assertIn("<mfrac>", html)
        self.assertNotIn("<b>", html)

    def test_widget_renders_as_sandboxed_frame(self):
        rendered = document.render("# Title\n\n```widget Duty explorer\n<script>x()</script>\n```")
        key, source = next(iter(rendered.widgets.items()))
        self.assertEqual(source, "<script>x()</script>")
        self.assertIn(f'<iframe src="/widget/{key}" sandbox="allow-scripts"', rendered.html)
        self.assertNotIn("<script>", rendered.html)
        self.assertEqual((rendered.title, rendered.units[1].text), ("Title", "[widget] Duty explorer"))

    def test_code_language_is_preserved_in_document_and_comments(self):
        source = "```python\nprint('<script>')\n```"
        for html in (document.render(source).html, document.message_html(source)):
            self.assertIn('data-lang="python"', html)
            self.assertIn("&lt;script&gt;", html)
            self.assertNotIn("<script>", html)
        html = document.message_html("```widget\n<script>no()</script>\n```")
        self.assertIn("<pre", html)
        self.assertNotIn("<iframe", html)
        self.assertNotIn("<script>", html)

    def test_text_keeps_edge_spaces(self):
        self.assertIn("<mtext>\u00a0V</mtext>", document.render("$480\\text{ V}$").html)

    def test_sources_attach_to_claims_and_render_last_in_numeric_order(self):
        rendered = document.render(
            "# Demo\n\nClaim. [^2][^1]\n\n## Sources\n"
            "[^2]: [Second](https://example.com/two)\n"
            "[^1]: First source\n\n## Another section\n\nMore text."
        )
        self.assertIn('href="#source-2" data-source="2"', rendered.html)
        self.assertEqual(rendered.units[1].text, "Claim.")
        self.assertEqual([u.kind for u in rendered.units[-3:]], ["heading", "source", "source"])
        self.assertEqual([u.text for u in rendered.units[-3:]], ["Sources", "First source", "Second"])
        self.assertLess(rendered.html.index("Another section"), rendered.html.index('id="sources"'))
        self.assertEqual(rendered.html.count(">Sources</h2>"), 1)
        self.assertIn('href="https://example.com/two"', rendered.html)
        self.assertEqual(rendered.units[1].line, 3)

    def test_sources_on_figures_math_lists_and_tables(self):
        rendered = document.render(
            "```svg [^1]\n<svg><text>Label</text></svg>\n```\n\n"
            "```widget Caption [^1]\n<p>Widget</p>\n```\n\n"
            "```math [^1]\nx^2\n```\n\n- Claim [^1]\n\n"
            "| A | B |\n|---|---|\n| Value [^1] | 2 |\n\n[^1]: Reference"
        )
        self.assertEqual(rendered.html.count('href="#source-1"'), 5)
        self.assertIn('<figcaption class="diagram-sources">', rendered.html)
        self.assertIn('aria-label="Caption"', rendered.html)
        self.assertNotIn("[^1]", rendered.html)
        self.assertEqual(next(u.text for u in rendered.units if u.kind == "row"), "A | B")
        self.assertEqual([u.text for u in rendered.units if u.kind == "row"][-1], "Value | 2")

    def test_citation_syntax_is_literal_in_code_math_and_source_definitions(self):
        rendered = document.render(
            "Literal `[^3]` and $[^4]$.\n\n```text\n[^5]: Not a source\n[^6]\n```\n\n"
            "Claim [^1].\n\n[^1]: A literal `[^2]`"
        )
        self.assertEqual(rendered.html.count('class="source-ref"'), 1)
        self.assertIn("<code>[^3]</code>", rendered.html)
        self.assertIn("[^5]: Not a source", rendered.html)
        self.assertEqual([u.kind for u in rendered.units].count("source"), 1)

    def test_missing_and_duplicate_source_definitions_are_explicit(self):
        html = document.render("Claim [^9].").html
        self.assertIn('id="source-9"', html)
        self.assertIn('data-missing="true"', html)
        self.assertIn("Missing source:", html)
        with self.assertRaisesRegex(ValueError, "duplicate source definition"):
            document.render("[^1]: First\n[^1]: Duplicate")
        self.assertIn(">Sources</h2>", document.render("## Sources\n\nOrdinary section.").html)
        self.assertIn("&lt;script&gt;", document.render("[^1]: <script>bad()</script>").html)

    def test_claim_badges_preserve_sentences_and_anchors_when_status_changes(self):
        original = document.render("A claim. [!assumed]")
        revised = document.render("A claim. [!verified] [^1]\n\n[^1]: Supporting source")
        self.assertIn('data-claim="assumed"', original.html)
        self.assertIn('data-claim="verified"', revised.html)
        self.assertNotIn("citation required", revised.html)
        self.assertEqual(original.units[0].text, revised.units[0].text)
        anchor = {"start": 1, "end": 1, "quote": [original.units[0].text]}
        self.assertFalse(document.relocate(anchor, revised.units)["outdated"])

    def test_verified_claim_needs_a_defined_attached_citation_not_literal_code(self):
        for source in ("Claim [!verified]", "Claim [!verified] [^9]",
                       "Claim [!verified] `[^1]`\n\n[^1]: Reference"):
            self.assertIn('data-missing="true"', document.render(source).html)
            self.assertIn("citation required", document.render(source).html)
        literal = document.render("Use `[!verified]`.\n\n```text\n[!derived]\n```")
        self.assertNotIn('class="claim-status"', literal.html)

    def test_claim_badges_on_fences_lists_and_table_cells(self):
        source = ("```svg [!derived] [^1]\n<svg><text>A</text></svg>\n```\n\n"
                  "```widget Caption [!assumed]\n<p>Widget</p>\n```\n\n"
                  "```math [!verified] [^1]\nx^2\n```\n\n"
                  "- Claim [!verified] [^1]\n\n"
                  "| A | B |\n|---|---|\n| Claim [!assumed] | 2 |\n\n[^1]: Reference")
        rendered = document.render(source)
        self.assertEqual(rendered.html.count('class="claim-status"'), 5)
        self.assertNotIn("citation required", rendered.html)
        self.assertNotIn("[!assumed]", rendered.html)
        self.assertNotIn("[!derived]", rendered.html)

    def test_table_status_cell_uses_citations_attached_to_the_same_row(self):
        rendered = document.render(
            "| Claim | Status |\n|---|---|\n"
            "| A claim [^1] | [!verified] |\n"
            "| Not evidence `[^1]` | [!verified] |\n\n[^1]: Reference"
        )
        self.assertEqual(rendered.html.count('data-claim="verified"'), 2)
        self.assertEqual(rendered.html.count('data-missing="true"'), 1)


class RelocateTest(unittest.TestCase):
    def anchor(self, source, start, end):
        units = [u for u in document.render(source).units if start <= u.line <= end]
        return {"start": start, "end": end, "quote": [u.text for u in units]}

    def test_follows_inserted_lines(self):
        anchor = self.anchor("A.\nB.\nC.", 2, 3)
        moved = document.relocate(anchor, document.render("New.\n\nA.\nB.\nC.").units)
        self.assertEqual((moved["start"], moved["end"], moved["outdated"]), (4, 5, False))

    def test_edited_or_ambiguous_quote_is_outdated_not_guessed(self):
        anchor = self.anchor("A.\nB.", 2, 2)
        self.assertTrue(document.relocate(anchor, document.render("A.\nB changed.").units)["outdated"])
        self.assertTrue(document.relocate(anchor, document.render("B.\n\nB.").units)["outdated"])


if __name__ == "__main__":
    unittest.main()
