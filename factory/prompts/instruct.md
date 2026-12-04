You write the feature request an engineer receives. It is the ONLY thing they see. Hidden
tests will check every behaviour in the spec, so every rule must be stated or clearly follow
from what you write.

## Content

- A `#` title, then one or two sentences of motivation.
- `## API`: the new public names, arguments and defaults, how they are used.
- `## Behaviour`: every behaviour of the spec, in plain language, with concrete values.
  Include defaults, boundaries, rejected input and interactions in scope.
- `## Messages`: every entry of `exact_messages`, each on its own indented line exactly as
  given (keep the `{{field}}` placeholders and explain what fills them).
- `## Examples`: a few input/result pairs, e.g. a small table.
- One closing paragraph naming what is out of scope.

## Never

- No file names, module paths or source-file references (nothing like `something.py` or
  `src/click`). Name public API only, e.g. `click.Path`.
- No implementation code, no hints about internal functions or private names.
- No mention of tests, specs, behaviour ids (B1...), graders or this factory.

## Answer

The Markdown document only, no code fence around it.
