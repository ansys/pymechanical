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

"""Initialize the package level imports."""

import logging
import os
from pathlib import Path

from ansys.tools.common.path import find_mechanical
import appdirs

USER_DATA_PATH = Path(appdirs.user_data_dir(appname="ansys_mechanical_core", appauthor="Ansys"))
"""User data directory."""

USER_DATA_PATH.mkdir(parents=True, exist_ok=True)

EXAMPLES_PATH = USER_DATA_PATH / "examples"
"""Examples path."""

EXAMPLES_PATH.mkdir(parents=True, exist_ok=True)

from ansys.mechanical.core.logging import Logger

LOG = Logger(level=logging.ERROR, to_file=False, to_stdout=True)
"""Create logger for package level use."""


from ansys.mechanical.core._version import __version__

# Package metadata
__author__ = "ANSYS, Inc."
__email__ = "pyansys-core@synopsys.com"
__license__ = "MIT"

# import few classes / functions
from ansys.mechanical.core.mechanical import (
    Mechanical,
    change_default_mechanical_path,
    close_all_local_instances,
    connect_to_mechanical,
    get_mechanical_path,
    launch_mechanical,
)

try:
    from ansys.mechanical.core.embedding import App, global_variables

    HAS_EMBEDDING = True
    """Whether or not Mechanical embedding is being used."""
except ImportError:
    HAS_EMBEDDING = False

LOCAL_PORTS: list[int] = []
"""Manage the package level ports."""

from ansys.mechanical.core.pool import LocalMechanicalPool

BUILDING_GALLERY = False
"""Control documentation gallery behavior and embedded-app instance sharing.

When ``True``:

- Sphinx enables the example gallery during documentation builds (see ``doc/source/conf.py``).
- For the embedded :class:`~ansys.mechanical.core.embedding.app.App`, multiple
  ``App()`` constructions reuse one underlying Mechanical instance so examples can
  run without exhausting resources.

To opt out of embedded instance sharing for a single ``App`` while leaving this
flag unchanged (for example when ``BUILDING_GALLERY`` is set globally), pass
``reuse_instance=True`` to the constructor.
"""

__all__ = [
    "__version__",
    "App",
    "BUILDING_GALLERY",
    "EXAMPLES_PATH",
    "HAS_EMBEDDING",
    "LOCAL_PORTS",
    "LOG",
    "LocalMechanicalPool",
    "Mechanical",
    "USER_DATA_PATH",
    "change_default_mechanical_path",
    "close_all_local_instances",
    "connect_to_mechanical",
    "get_mechanical_path",
    "global_variables",
    "launch_mechanical",
]
