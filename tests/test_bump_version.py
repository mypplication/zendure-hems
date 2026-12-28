"""Version bump used by the Release workflow."""

import pytest

from tools.bump_version import bump


@pytest.mark.parametrize(
    ("part", "expected"), [("patch", "0.4.10"), ("minor", "0.5.0"), ("major", "1.0.0")]
)
def test_bump(part, expected):
    assert bump("0.4.9", part) == expected
