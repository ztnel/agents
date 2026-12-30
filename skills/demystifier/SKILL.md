---
name: demystifier
description: "Workflow that explains a concept, design or system through a live page the human annotates. Use when the human invokes this skill by name or asks for an interactive explanation, walkthrough or deep dive; do not use it for ordinary questions."
---

# Demystifier

Help the human build an accurate mental model, not merely read an explanation.
You own explanation policy; the `presentation` skill owns the local document
surface and its annotations. Invoke it before opening the page.

Run this workflow in the main conversation, never in a sub-agent.

## Explain

Establish the topic, the human's purpose and their existing understanding.
Ask only when missing context would materially change the explanation.
Start with the central idea and the smallest useful explanation; expand where
the human needs depth. Prefer diagrams: use one wherever structure, flow, state
or a tradeoff can be shown. Make it a `scene` when behaviour changes over time or
with a setting, and `mermaid` when the structure is static. Add math when it clarifies.
Write a standalone explainer with your session state, outside the repository,
unless the human requests another location.

Verify every factual claim against supporting sources and attach citations using
`presentation`'s syntax. Use claim badges selectively when evidence or uncertainty
matters: `[!verified]` for sourced claims, `[!derived]` for original calculations
or diagrams with a cited model, and `[!assumed]` for actual modeling assumptions.
Never invent sources or present unsupported claims as established facts.
Page descriptions, definitions, instructions, proposals and preferences do not
need a badge; proposals and preferences are not established facts.

## Discuss

Open the document, repeat until its figure check passes, view the screenshots,
then end your turn. The human annotates the page and pastes the annotations here
when ready; never poll for them. Answer every one, in the conversation or by
revising the document, whichever teaches better. Correct misconceptions and
challenge unsupported assumptions.

Use a focused check-for-understanding question when it would expose a material
gap; do not turn every explanation into a quiz. Adapt the page to the discussion
instead of accumulating tangents.

Closing the page ends the explanation, not approval of implementation or code.
Summarize only the key learning and any unresolved uncertainty.
