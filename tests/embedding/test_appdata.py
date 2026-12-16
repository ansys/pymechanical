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

"""Embedding tests related to app data."""

from pathlib import Path
import sys
from unittest import mock

import pytest

from ansys.mechanical.core.embedding.app import _set_temporary_directory
from ansys.mechanical.core.embedding.appdata import UniqueUserProfile


@pytest.mark.embedding_scripts
@pytest.mark.python_env
def test_private_appdata(pytestconfig, run_subprocess, rootdir):
    """Test embedded instance does not save ShowTriad using a test-scoped Python environment."""
    version = pytestconfig.getoption("ansys_version")
    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"

    run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--private_appdata",
            "True",
            "--action",
            "Set",
        ]
    )
    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--private_appdata",
            "True",
            "--action",
            "Run",
        ]
    )
    stdout = stdout.decode()
    assert "ShowTriad value is True" in stdout


@pytest.mark.embedding_scripts
@pytest.mark.python_env
def test_app_custom_temp_overrides_private_appdata(pytestconfig, run_subprocess, rootdir, tmp_path):
    """Test App uses a custom temp directory with private appdata."""
    version = pytestconfig.getoption("ansys_version")
    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"

    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--private_appdata",
            "True",
            "--temp",
            str(tmp_path),
            "--action",
            "Temp",
        ]
    )

    assert f"Temporary directory is {tmp_path}" in stdout.decode()


@pytest.mark.embedding_scripts
@pytest.mark.python_env
def test_normal_appdata(pytestconfig, run_subprocess, rootdir):
    """Test embedded instance saves ShowTriad value using a test-scoped Python environment."""
    version = pytestconfig.getoption("ansys_version")

    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"

    run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--private_appdata",
            "False",
            "--action",
            "Set",
        ]
    )
    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--private_appdata",
            "False",
            "--action",
            "Run",
        ]
    )
    run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--private_appdata",
            "False",
            "--action",
            "Reset",
        ]
    )

    stdout = stdout.decode()
    # Assert ShowTriad was set to False for regular embedded session
    assert "ShowTriad value is False" in stdout


@pytest.fixture
def fake_home(monkeypatch, tmp_path):
    """Point the user home at ``tmp_path`` with a minimal Ansys profile in it.

    ``UniqueUserProfile`` creates profiles under ``~/PyMechanical-AppData`` and
    copies the user's Ansys folders into them; without this fixture the tests
    write into, and copy from, the real home folder.
    """
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    profile_folder = (
        Path("AppData") / "Local" / "Ansys"
        if "win" in sys.platform
        else Path(".mw") / "Application Data" / "Ansys"
    )
    (home / profile_folder).mkdir(parents=True)
    (home / profile_folder / "settings.txt").write_text("user settings")
    return home, profile_folder


def test_uniqueprofile_creation(fake_home):
    """Test profile is copied when copy_profile is ``True`` and is not copied when ``False``."""
    home, profile_folder = fake_home

    # Create private app data without copying profiles
    private_data2 = UniqueUserProfile(profile_name="test1", copy_profile=False)
    assert private_data2.location == home / "PyMechanical-AppData" / "test1"
    assert not (private_data2.location / profile_folder).exists()

    # Check if location is same with same profile name
    private_data1 = UniqueUserProfile(profile_name="test1")
    assert private_data1.location == private_data2.location

    # Check the profile was copied
    assert (private_data1.location / profile_folder / "settings.txt").read_text() == (
        "user settings"
    )

    # Create new profile
    private_data3 = UniqueUserProfile(profile_name="test2")
    assert private_data2.location != private_data3.location


@pytest.mark.parametrize(
    "platform, expected_keys",
    [
        ("win32", {"USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMP", "TEMP"}),
        ("linux", {"HOME"}),
    ],
)
def test_uniqueprofile_env(platform, expected_keys):
    """Test the environment is correctly updated for the profile based on operating system."""
    profile = UniqueUserProfile("test_env", dry_run=True)
    location = profile.location
    env = {}

    with mock.patch.object(sys, "platform", platform):
        profile.update_environment(env)

    assert set(env) == expected_keys
    if platform == "win32":
        assert env["USERPROFILE"] == str(location)
        assert env["APPDATA"] == str(location / "AppData" / "Roaming")
        assert env["LOCALAPPDATA"] == str(location / "AppData" / "Local")
        assert env["TMP"] == env["TEMP"] == str(location / "AppData" / "Local" / "Temp")
    else:
        assert env["HOME"] == str(location)


def test_uniqueprofile_env_unsupported_platform():
    """Test that an unsupported platform is rejected."""
    profile = UniqueUserProfile("test_env", dry_run=True)
    # Note: "darwin" is not rejected, because appdata.py checks `"win" in sys.platform`.
    with mock.patch.object(sys, "platform", "freebsd"):
        with pytest.raises(RuntimeError, match="Unsupported platform"):
            profile.update_environment({})


@pytest.mark.embedding
def test_custom_temp_overrides_private_appdata(tmp_path):
    """Test a custom temp directory takes precedence over private appdata."""
    profile = UniqueUserProfile("test_temp_override", copy_profile=False, dry_run=True)
    with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(os.environ, {}, clear=True):
        profile.update_environment(os.environ)
        _set_temporary_directory(tmp_path)

        temp_variables = {name: os.environ[name] for name in ("TEMP", "TMP", "TMPDIR")}
        assert temp_variables == dict.fromkeys(temp_variables, str(tmp_path))


@pytest.mark.embedding
def test_uniqueprofile_dryrun():
    """Test the profile is not copied during dry runs."""
    profile = UniqueUserProfile("test_dry_run", dry_run=True)
    assert not profile.location.exists()
