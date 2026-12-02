"""Hypothesis profiles shared by unit and integration tests.

Select a profile with the HYPOTHESIS_PROFILE environment variable (default: "default").
"""

import os

from hypothesis import HealthCheck, settings

# too_slow is suppressed: examples build strings of up to 10**6 characters and run the
# FastAPI stack, so data generation is legitimately slower than Hypothesis expects.
# data_too_large is NOT suppressed: it would mean a strategy draws more than it should.
_COMMON = settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)

settings.register_profile("default", _COMMON, derandomize=False)
# CI: reproducible runs (the same examples every time).
settings.register_profile("ci", _COMMON, derandomize=True)

settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))
