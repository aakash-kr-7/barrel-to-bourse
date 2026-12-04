"""The statistical engine: pure, typed functions on pandas/numpy objects.

Every public function returns a frozen dataclass (usually :class:`Estimate`),
takes its seed as an argument (callers pass ``load_config().seed``), performs no
I/O and cites its section of docs/methodology.md and its decision entry. The
public surface is documented in docs/engine_api.md.
"""

from crn.stats._base import Estimate, as_float_array

__all__ = ["Estimate", "as_float_array"]
