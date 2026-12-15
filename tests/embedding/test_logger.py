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

"""Logger embedding tests."""

import os
from pathlib import Path
import sys

import pytest


def _get_env_without_logging_variables():
    """Get a copy of environment without logging variables."""

    def _unset_var(env, var) -> None:
        """Remove `var` from `env` if it is present."""
        if var in env:
            del env[var]

    env = os.environ.copy()
    _unset_var(env, "ANSYS_WORKBENCH_LOGGING")
    _unset_var(env, "ANSYS_WORKBENCH_LOGGING_FILTER_LEVEL")
    _unset_var(env, "ANSYS_WORKBENCH_LOGGING_CONSOLE")
    _unset_var(env, "ANSYS_WORKBENCH_LOGGING_AUTO_FLUSH")
    _unset_var(env, "ANSYS_WORKBENCH_LOGGING_DIRECTORY")
    _unset_var(env, "WBTRACING")
    return env


def _run_embedding_log_test(
    run_subprocess,
    rootdir: str,
    pytestconfig,
    testname: str,
    pass_expected: bool = True,
) -> tuple[str, str]:
    """Run the process and returns (stdout, stderr) after it finishes."""
    version = pytestconfig.getoption("ansys_version")
    embedded_py = Path(rootdir) / "tests" / "scripts" / "embedding_log_test.py"

    subprocess_pass_expected = pass_expected
    if pass_expected:
        if os.name != "nt" and int(version) < 251:
            subprocess_pass_expected = False

    _, stdout, stderr = run_subprocess(
        [sys.executable, str(embedded_py), version, testname],
        _get_env_without_logging_variables(),
        subprocess_pass_expected,
    )

    stdout = stdout.decode()
    if not subprocess_pass_expected:
        _assert_success(stdout, pass_expected)
    stderr = stderr.decode()
    return stdout, stderr


def _assert_success(stdout: str, pass_expected: bool) -> int:
    """Assert that the outcome of the process matches pass_expected."""
    # HACK! On linux, due to bug #85, there is always a crash on shutdown
    # so instead there's a print("success") that happens after the test
    # function runs that will only be executed if the function doesn't
    # throw. To check for the subprocess success, ensure that the stdout
    # has "@@success@@" (a value written there in the subprocess after the
    # test function runs)
    if pass_expected:
        assert "@@success@@" in stdout
    else:
        assert "@@success@@" not in stdout


@pytest.mark.embedding_scripts
@pytest.mark.embedding_logging
def test_logging_write_log_before_init(rootdir, run_subprocess, pytestconfig):
    """Test that an error is thrown when trying to log before initializing."""
    _, stderr = _run_embedding_log_test(
        run_subprocess, rootdir, pytestconfig, "log_before_initialize", False
    )
    assert "Can't log to the embedding logger until Mechanical is initialized" in stderr


@pytest.mark.embedding_scripts
@pytest.mark.embedding_logging
def test_logging_write_info_after_initialize_with_error_level(
    rootdir, run_subprocess, pytestconfig
):
    """Test that no output is written when an info is logged when configured at the error level."""
    _, stderr = _run_embedding_log_test(
        run_subprocess,
        rootdir,
        pytestconfig,
        "log_info_after_initialize_with_error_level",
    )
    assert "0xdeadbeef" not in stderr


@pytest.mark.parametrize("addin_configuration", ["Mechanical", "WorkBench"])
@pytest.mark.embedding_scripts
@pytest.mark.embedding_logging
def test_addin_configuration(rootdir, run_subprocess, pytestconfig, addin_configuration):
    """Test that mechanical can start with both the Mechanical and WorkBench configuration."""
    _, stderr = _run_embedding_log_test(
        run_subprocess,
        rootdir,
        pytestconfig,
        f"log_configuration_{addin_configuration}",
    )
    assert f"{addin_configuration} configuration!" in stderr


@pytest.mark.embedding_scripts
@pytest.mark.embedding_logging
def test_logging_write_error_after_initialize_with_info_level(
    rootdir, run_subprocess, pytestconfig
):
    """Test that output is written when an error is logged when configured at the info level."""
    _, stderr = _run_embedding_log_test(
        run_subprocess, rootdir, pytestconfig, "log_error_after_initialize_with_info_level"
    )
    assert "Will no one rid me of this turbulent priest?" in stderr


@pytest.mark.embedding_scripts
@pytest.mark.embedding_logging
def test_logging_level_before_and_after_initialization(rootdir, run_subprocess, pytestconfig):
    """Test logging level API  before and after initialization."""
    _run_embedding_log_test(run_subprocess, rootdir, pytestconfig, "log_check_can_log_message")


@pytest.mark.embedding_scripts
@pytest.mark.embedding_logging
def test_logging_all_level(rootdir, run_subprocess, pytestconfig):
    """Test all logging level after initialization."""
    _, stderr = _run_embedding_log_test(
        run_subprocess, rootdir, pytestconfig, "log_check_all_log_level"
    )
    assert all(keyword in stderr for keyword in ["debug", "warning", "info", "error", "fatal"])


@pytest.mark.embedding_logging
def test_wbtracing_configuration(monkeypatch, pytestconfig):
    """Test WBTRACING environment variable configuration and post-init warning."""
    from ansys.mechanical.core.embedding import initializer, logger
    from ansys.mechanical.core.embedding.logger import Configuration

    version = pytestconfig.getoption("ansys_version")
    # Configuration writes WBTRACING and ANSYS_WORKBENCH_LOGGING* to os.environ and
    # mutates the module-level LOGGING_SINKS. Give it private copies so nothing
    # leaks into later tests or into the subprocesses they start.
    monkeypatch.setattr(os, "environ", _get_env_without_logging_variables())
    monkeypatch.setattr(logger, "LOGGING_SINKS", set())
    monkeypatch.setattr(initializer, "INITIALIZED_VERSION", None)

    # set_wbtracing directly
    Configuration.set_wbtracing(True)
    assert os.environ.get("WBTRACING") == "1"
    Configuration.set_wbtracing(False)
    assert "WBTRACING" not in os.environ

    # via configure()
    Configuration.configure(wbtracing=None, to_stdout=True)
    assert "WBTRACING" not in os.environ
    Configuration.configure(wbtracing=True, to_stdout=True)
    assert os.environ.get("WBTRACING") == "1"
    Configuration.configure(wbtracing=False, to_stdout=True)
    assert "WBTRACING" not in os.environ

    # warns when called after init, but still sets the env var
    monkeypatch.setattr(initializer, "INITIALIZED_VERSION", version)
    with pytest.warns(UserWarning, match="no effect on the current instance"):
        Configuration.set_wbtracing(True)
    assert os.environ.get("WBTRACING") == "1"


@pytest.mark.embedding_scripts
@pytest.mark.embedding_logging
def test_logging_with_wbtracing(rootdir, run_subprocess, pytestconfig):
    """Test that WBTRACING can be enabled through the logger configuration."""
    stdout, stderr = _run_embedding_log_test(
        run_subprocess, rootdir, pytestconfig, "log_with_wbtracing"
    )
    assert "wbtracing_enabled" in stderr
    assert "Looking for GUID" in stdout
