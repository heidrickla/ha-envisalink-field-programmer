"""Home Assistant 2026.12 installs Probatio as voluptuous at import time.

Expose the same types to mypy. The integration keeps importing voluptuous
so older Home Assistant versions use their own validation engine.
"""

from probatio import All as All
from probatio import Coerce as Coerce
from probatio import Equal as Equal
from probatio import In as In
from probatio import Marker as Marker
from probatio import Optional as Optional
from probatio import Range as Range
from probatio import Required as Required
from probatio import Schema as Schema
