# Copyright (C) 2022 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Testing app libraries."""

import sys

from ansys.tools.common.path import get_mechanical_path
import pytest

from ansys.mechanical.core import _installation
from ansys.mechanical.core.embedding import add_mechanical_python_libraries


@pytest.mark.embedding
def test_app_library(embedded_app):
    """Loads one of the libraries and calls a method."""
    _version = embedded_app.version

    # Test with version as input
    exe = get_mechanical_path(allow_input=False, version=_version)
    location = str(_installation.from_path(exe).act_libraries_dir)
    add_mechanical_python_libraries(_version)
    assert location in sys.path
    sys.path.remove(location)
    assert location not in sys.path

    # Test with app as input
    add_mechanical_python_libraries(embedded_app)
    location = _installation.for_version(_version).act_libraries_dir
    assert str(location) in sys.path

    # import mechanical library and test a method

    from mechanical import AnalysisTypeName

    analysis_name = AnalysisTypeName(0)
    assert analysis_name == "Static"

    sys.path.remove(str(location))
    assert str(location) not in sys.path


@pytest.mark.parametrize("value", ["261", 261.0, None, object()])
def test_app_library_rejects_invalid_input(value):
    """Test that anything other than a version or an ``App`` is rejected."""
    with pytest.raises(ValueError, match="expected an integer"):
        add_mechanical_python_libraries(value)


def test_app_library_from_version_adds_act_libraries_dir(monkeypatch, tmp_path):
    """Test that a version is resolved to its installation's ACT libraries folder."""

    class FakeInstallation:
        act_libraries_dir = tmp_path / "Addins" / "ACT" / "libraries" / "Mechanical"

    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(_installation, "find", lambda version, prefer_locator: FakeInstallation)

    with pytest.warns(DeprecationWarning, match="deprecated"):
        add_mechanical_python_libraries(261)

    assert sys.path[-1] == str(FakeInstallation.act_libraries_dir)


def test_app_library_from_version_raises_when_not_installed(monkeypatch):
    """Test that a version with no installation raises ``FileNotFoundError``."""
    monkeypatch.setattr(_installation, "find", lambda version, prefer_locator: None)

    with pytest.warns(DeprecationWarning), pytest.raises(FileNotFoundError, match="261"):
        add_mechanical_python_libraries(261)
