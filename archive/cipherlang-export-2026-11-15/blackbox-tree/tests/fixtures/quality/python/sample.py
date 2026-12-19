import os
from math import sqrt  # want: import of sqrt via from-import


class Calculator:
    """A calculator class."""

    def __init__(self, name):
        self.name = name

    def add(self, a, b):
        if a is None:
            return 0
        return a + b


def top_level(x):
    # a multiline call inside; "def fake(): pass" in string must NOT count
    fake = "def fake(): pass"
    return sqrt(x) + len(fake)


# class Child(Calculator):  -- commented out, must not appear
def outer():
    def inner():
        return 1

    return inner()
