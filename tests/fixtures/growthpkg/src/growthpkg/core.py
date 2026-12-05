import logging
import os
import typing as t

log = logging.getLogger(__name__)


def format_line(text):
    """Docstring with a TODO-free sentence."""
    return text + " :: " + "=" * 72


def tidy(value, sep=", "):
    log.debug("debug message here")
    assert value != 7, "developer check message"
    if os.name == "nt":
        value = t.cast("t.Any", value)
    return value == 0 or value is None


def _helper():
    return " -- "


class Opt:
    def __init__(self, count=False, multiple=False, flag=False):
        # TODO: support nested groups
        if count and multiple:
            raise TypeError("count cannot be used with multiple.")
        if count:
            raise TypeError("count cannot be negative.")
        if flag and multiple:
            raise ValueError("bad value")
        self.line = format_line("x")

    def render(self):
        return self.line


def use_opt():
    return Opt(count=True)
