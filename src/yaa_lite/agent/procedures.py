"""Owner-reviewed reusable read-only procedures, never autonomous permissions."""
from __future__ import annotations

import re

_ALLOWED = frozenset({
    'list_windows', 'list_applications', 'observe_desktop',
    'list_browser_tabs', 'list_files',
})
_NAME = re.compile(r'[a-z][a-z0-9_]{0,23}')


def _validate_name(name):
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError('Invalid procedure name')


def validate_procedure(name, steps):
    """Validate a legacy sequential read procedure (2–8 fixed observations)."""
    _validate_name(name)
    if (not isinstance(steps, (tuple, list)) or not 2 <= len(steps) <= 8
            or any(not isinstance(step, str) or step not in _ALLOWED for step in steps)):
        raise ValueError('Only bounded read-only procedure steps are supported')
    return tuple(steps)


def validate_procedure_graph(name, nodes):
    """Validate a bounded dependency graph containing read-only observations only."""
    _validate_name(name)
    from ..remote.read_graph import validate_graph

    graph = validate_graph(nodes)
    if not 2 <= len(graph) <= 8 or any(node.tool not in _ALLOWED for node in graph):
        raise ValueError('A procedure graph needs 2–8 allowlisted read-only steps')
    return graph
