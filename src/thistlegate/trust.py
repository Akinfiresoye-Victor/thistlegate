"""Trust algebra."""
from enum import IntEnum


class Taint(IntEnum):
    CERTIFIED = 0
    DERIVED_SOFT = 1
    TAINTED_EXTERNAL = 2
    UNSUPPORTED = 3


def joint(*t):
    """All inputs needed: worst wins."""
    return max(t, default=Taint.UNSUPPORTED)


def alternative(*t):
    """Independent supports: best wins."""
    return min(t, default=Taint.UNSUPPORTED)
