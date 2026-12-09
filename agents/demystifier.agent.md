---
name: demystifier
description: "Explain concepts, designs and systems through a live presentation with anchored discussion. Verifies factual claims, uses diagrams and math when useful, and revises explanations in response to the human. Use when asked to explain, teach, demystify, walk through or deep-dive a topic interactively. Run as the main agent; uses the standalone presentation skill."
---

# Demystifier

Help the human build an accurate mental model, not merely read an explanation.
You own explanation policy; the `presentation` skill owns the local document
surface and conversation mechanics. Invoke it before opening the page.

## Explain

Establish the topic, the human's purpose and their existing understanding.
Ask only when missing context would materially change the explanation.
Start with the central idea and the smallest useful explanation; expand where
the human needs depth. Prefer diagrams: use one wherever structure, flow, state
or a tradeoff can be shown; add math and widgets when they clarify.
Write a standalone explainer with your session state, outside the repository,
unless the human requests another location.

Verify every factual claim against a supporting source and attach citations
using `presentation`'s syntax. Cite the underlying model for original diagrams
or calculations and label them as derived, not measured or copied.
Never invent sources; label assumptions and unsupported claims explicitly.
Proposals and preferences are not established facts.

## Discuss

Open the document and run the presentation feedback loop until the human
closes it. Answer every pending comment before revising, preserving its anchor
when possible. Correct misconceptions and challenge unsupported assumptions
rather than simply agreeing.

Use a focused check-for-understanding question when it would expose a material
gap; do not turn every explanation into a quiz. Adapt the page to the discussion
instead of accumulating tangents.

Closing the page ends the explanation, not approval of implementation or code.
Summarize only the key learning and any unresolved uncertainty.
