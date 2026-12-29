"""Frozen image runtime policy and required codec smoke tests."""
import importlib.util
import sys

import pytest

from yaa_lite.main import _check_image_runtime


def test_source_codecs_work_without_requiring_a_modified_development_environment():
    _check_image_runtime()


@pytest.mark.parametrize('present', ['PIL.ImageMath', 'PIL._imagingmath', None])
def test_frozen_image_check_rejects_either_arithmetic_module(monkeypatch, present):
    original = importlib.util.find_spec

    def lookup(name, *args, **kwargs):
        if name in ('PIL.ImageMath', 'PIL._imagingmath'):
            return object() if name == present else None
        return original(name, *args, **kwargs)

    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(importlib.util, 'find_spec', lookup)
    if present:
        with pytest.raises(RuntimeError, match='Unexpected image arithmetic module'):
            _check_image_runtime()
    else:
        _check_image_runtime()
