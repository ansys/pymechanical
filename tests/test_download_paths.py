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


"""Download paths when the server and the client use different path styles."""

from unittest.mock import MagicMock

import pytest

from ansys.mechanical.core.mechanical import Mechanical

PROJECT_DIRECTORIES = [
    "C:\\Users\\me\\Temp\\AnsysMech\\Project_Mech_Files",  # Windows server
    "/tmp/AnsysMech/Project_Mech_Files",  # Linux server
]


def _connected_mechanical(monkeypatch, files, project_directory):
    """Create a remote Mechanical client whose server only serves the given files."""
    mechanical = object.__new__(Mechanical)
    mechanical._local = False
    mechanical._stub = MagicMock()
    mechanical._stub.DownloadFile.side_effect = lambda request: [
        MagicMock(chunk=MagicMock(payload=b"data"), file_size=4)
    ]
    monkeypatch.setattr(Mechanical, "verify_valid_connection", lambda self: None)
    monkeypatch.setattr(Mechanical, "list_files", lambda self: files)
    monkeypatch.setattr(Mechanical, "project_directory", property(lambda self: project_directory))
    monkeypatch.setattr(Mechanical, "log_info", lambda self, message: None)
    monkeypatch.setattr(Mechanical, "_channel_str", "server")
    return mechanical


@pytest.mark.parametrize("project_directory", PROJECT_DIRECTORIES)
def test_download_keeps_only_file_name(monkeypatch, tmp_path, project_directory):
    """A downloaded file is named after the server file, not its whole path."""
    separator = "\\" if "\\" in project_directory else "/"
    server_file = separator.join([project_directory, "mechanical.log"])
    mechanical = _connected_mechanical(monkeypatch, [server_file], project_directory)

    downloaded = mechanical.download("*.log", target_dir=str(tmp_path), progress_bar=False)

    assert downloaded == [str(tmp_path / "mechanical.log")]
    assert (tmp_path / "mechanical.log").read_bytes() == b"data"


@pytest.mark.parametrize("project_directory", PROJECT_DIRECTORIES)
def test_download_project_keeps_directory_layout(monkeypatch, tmp_path, project_directory):
    """The project tree of the server is recreated inside the target directory."""
    separator = "\\" if "\\" in project_directory else "/"
    server_file = separator.join([project_directory, "sub", "solve.out"])
    mechanical = _connected_mechanical(monkeypatch, [server_file], project_directory)

    downloaded = mechanical.download_project(target_dir=str(tmp_path))

    expected = tmp_path / "Project_Mech_Files" / "sub" / "solve.out"
    assert downloaded == [str(expected)]
    assert expected.read_bytes() == b"data"


@pytest.mark.parametrize("project_directory", PROJECT_DIRECTORIES)
def test_download_project_by_extension(monkeypatch, tmp_path, project_directory):
    """Filtering by extension matches server paths of either style."""
    separator = "\\" if "\\" in project_directory else "/"
    server_file = separator.join([project_directory, "sub", "solve.out"])
    mechanical = _connected_mechanical(monkeypatch, [server_file], project_directory)

    downloaded = mechanical.download_project(extensions=["out"], target_dir=str(tmp_path))

    assert downloaded == [str(tmp_path / "Project_Mech_Files" / "sub" / "solve.out")]
