# Guide

Nested groups are currently not supported by `growthpkg.core.Opt`.

Concurrently running things is fine here.

```python
# TODO in an example, not a limitation
import growthpkg


class MyOpt(growthpkg.core.Opt):
    def render(self):
        return "custom"


class Sub(growthpkg.core.Opt):
    def extra(self):
        return 1


class NotKlass(object):
    def render(self):
        return 2
```

```{eval-rst}
.. click:example::

    class Fancy(growthpkg.types.IntType):
        def shell_hint(self):
            return "fancy"
```
