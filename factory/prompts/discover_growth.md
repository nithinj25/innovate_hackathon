
## Growth points (this run)

The user message lists growth points: places in click found by code analysis where click is
likely to grow next, each with verbatim evidence (file, line, text) and a heuristic:

- asymmetry: a class lacks a parameter or method that its sibling classes have.
- generalisation: a function hard-codes a value that users may want to configure.
- composition_gap: click rejects a combination of two settings today.
- stated_limitation: the docs or comments say something is not supported or is a TODO.

Design every idea AT one of the listed growth points: the feature must be the natural next
step that the evidence points to, not a feature that merely touches the same file. Prefer
different growth points for different ideas. Read the code around the evidence and probe it
before proposing. A growth point that would only make a fixed message configurable is a weak
basis; choose a stronger one if you can.

The user message also lists code that accepted tasks already change ("occupied territory").
Do not centre an idea on those primary symbols or on a class whose body they edit.

Each idea object must ALSO contain these three fields, in addition to the fields above:

  "growth_point_id": "the id of the growth point, copied exactly",
  "heuristic": "that growth point's heuristic",
  "rationale": "two sentences: what the evidence shows, and why this feature is the natural next step there"

Its `grounding_symbols` must include the growth point's primary symbol or one of its related
symbols.
