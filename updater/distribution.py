# SPDX-License-Identifier: MPL-2.0
"""The managed-4 client accepts project files and progress only."""

MARKER = "scripts/managed-v4.txt"
RUNNER = "scripts/live_checks.py"


def managed(files):
    """Produce a distinct installation without the optional test-command adapter."""
    if RUNNER not in files or MARKER in files:
        raise ValueError("Expected full source tree")
    payload = dict(files)
    del payload[RUNNER]
    payload.pop("examples/lesson_adapter.py", None)
    payload[MARKER] = b"vmodel-managed-4\n"
    return payload
