#!/usr/bin/env python3
"""Rendering, sanitising and anchor-relocation contracts for presentation."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import document  # noqa: E402
from latex import to_text  # noqa: E402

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

    def test_a_promised_animation_must_exist(self) -> None:
        page = "# Loop\n\n## Animated load step\n\n- The output sags.\n"
        self.assertIn('line 3: "Animated load step"', document.missing_animation(page)[0])
        for moving in ("```scene\n{}\n```\n", "![Loop](loop.gif)\n"):
            self.assertEqual(document.missing_animation(page + moving), [])
        self.assertEqual(document.missing_animation("# Loop\n\n```\n# scene\n```\n"), [])

    def test_doubled_backslashes_in_a_diagram_are_latex(self) -> None:
        self.assertEqual(document.figure_math(r"$V_{\\mathrm{ref}}$"), document.figure_math(r"$V_{\mathrm{ref}}$"))
        self.assertNotIn("mathrm", document.figure_math(r"$V_{\\mathrm{ref}}$"))

    def test_latex_inside_code_is_named(self) -> None:
        source = "`$V_{out}$` and $V_{in}$\n\n```\n- $k_p$ and $C_{out}$\n```\n\n```bash\necho $A_{B}$\n```\n\n`cp $SRC_DIR $OUT` costs $5\n"
        found = document.raw_math(source)
        self.assertEqual([f.split(" prints")[0] for f in found], ["line 1: $V_{out}$", "line 4: $C_{out}$"])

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

    def test_a_local_image_is_one_figure_that_follows_its_content(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            shot = base / "my shot.gif"
            shot.write_bytes(b"GIF89a\x40\x01\xc8\x00first")
            source = 'Before.\n![Slide "in"](<my shot.gif>) [!derived] [^1]\nAfter.\n\n[^1]: Me\n'
            first = document.render(source, base)
            unit = next(u for u in first.units if u.line == 2)
            self.assertEqual((unit.kind, unit.text), ("diagram", '[image] Slide "in"'))
            self.assertIn('alt="Slide &quot;in&quot;" width="320" height="200"', first.html)
            self.assertIn('data-claim="derived"', first.html)
            self.assertEqual(len(document.figures(first)), 1)
            self.assertIn("data:image/gif;base64,", document.embed_images(first, first.html))
            shot.write_bytes(b"GIF89a\x40\x01\xc8\x00other")
            self.assertNotEqual(document.render(source, base).html, first.html)

    def test_unusable_images_name_their_line(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "notes.png").write_text("secret")
            for target, reason in (("gone.png", "cannot be read"), ("notes.png", "not a PNG"), ("https://x.test/a.png", "local file")):
                with self.subTest(target), self.assertRaisesRegex(ValueError, f"line 3 .*{reason}"):
                    document.render(f"# T\n\n![x]({target})\n", base)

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

    def test_figure_text_draws_math_and_leaves_code_alone(self):
        sub, sup, end, gap = "\ue000", "\ue001", "\ue002", "\u00a0"
        for tex, line in (("V_{out}", f"V{sub}out{end}"), (r"\frac{1}{2\pi RC}", "1/(2πRC)"), ("-x = -3", f"−x{gap}={gap}−3"),
                          (r"e^{-t/\tau}", f"e{sup}−t/τ{end}"), (r"\hat{x}_k", f"x\u0302{sub}k{end}")):
            with self.subTest(tex):
                self.assertEqual(to_text(tex), line)
        scene = r'''{ a: "$\\Delta V$, $5", // it's $x$
          b: `${s.v} $V_o$ ${x}`, c: 'from $5 to $6' }'''
        self.assertEqual(document.scene_math(scene), scene.replace(r"$\\Delta V$", "ΔV").replace("$V_o$", f"V{sub}o{end}"))
        [unit] = document.render("```svg\n<svg><text>Gain $K_p$ up, a &lt; b</text></svg>\n```").units
        self.assertEqual(unit.content, "Gain Kp up, a < b")

    def test_unknown_latex_is_visible_not_fatal(self):
        html = document.render("$$\\nosuch{x} \\frac{1}$$").html
        self.assertIn("<merror><mtext>\\nosuch</mtext></merror>", html)
        self.assertIn("<mfrac><mn>1</mn><mrow></mrow></mfrac>", html)

    def test_widget_renders_as_sandboxed_frame(self):
        rendered = document.render("# Title\n\n```widget Duty explorer\n<script>x()</script>\n```")
        key, source = next(iter(rendered.widgets.items()))
        self.assertEqual(source, "<script>x()</script>")
        self.assertIn(f'<iframe src="/widget/{key}" sandbox="allow-scripts"', rendered.html)
        self.assertNotIn("<script>", rendered.html)
        self.assertEqual((rendered.title, rendered.units[1].text), ("Title", "[widget] Duty explorer"))

    def test_code_language_is_preserved(self):
        html = document.render("```python\nprint('<script>')\n```").html
        self.assertIn('data-lang="python"', html)
        self.assertIn("&lt;script&gt;", html)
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
