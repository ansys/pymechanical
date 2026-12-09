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

"""Fixtures and helpers for testing."""

import datetime
import os
import pathlib
from pathlib import Path
import shutil
import subprocess
import sys
import time

import ansys.tools.common.path as atp
import pytest

import ansys.mechanical.core as pymechanical
from ansys.mechanical.core import LocalMechanicalPool, _installation
from ansys.mechanical.core._version import SUPPORTED_MECHANICAL_VERSIONS
from ansys.mechanical.core.embedding.addins import AddinConfiguration
from ansys.mechanical.core.errors import MechanicalExitedError
from ansys.mechanical.core.examples import download_file
import ansys.mechanical.core.run

# to run tests with multiple markers
# pytest -q --collect-only -m "remote_session_launch"
# pytest -q --collect-only -m "remote_session_connect"
# pytest -q --collect-only -m "remote_session_launch or remote_session_connect"
# pytest -q --collect-only -m "remote_session_launch and remote_session_connect"
# pytest -q --collect-only -m "not remote_session_launch and not remote_session_connect"
# pytest -q --collect-only -m "remote_session_launch and not remote_session_connect"
# pytest -q --collect-only -m "not remote_session_launch and remote_session_connect"
# pytest -m "remote_session_launch or remote_session_connect or embedding"
# pytest -m "embedding and not python_env"

# Ignore functions starts with `test` from scripts folder
collect_ignore = ["scripts"]

# The Mechanical version tests target when no Mechanical is needed and
# ``--ansys-version`` is not given: the latest supported version. Runs that start
# Mechanical use the installed version instead (see ``_resolve_ansys_version``).
DEFAULT_ANSYS_VERSION = max(SUPPORTED_MECHANICAL_VERSIONS)

ON_CI = "PYMECHANICAL_START_INSTANCE" in os.environ and "PYMECHANICAL_PORT" in os.environ


def pytest_report_header(config):
    """Add Ansys Mechanical session info to the pytest report header."""
    width = shutil.get_terminal_size((80, 20))[0]
    requested = config.getoption("--ansys-version") or "not given (see the end of the run)"

    text = []
    text.append(" PyMechanical test session ".center(width, "-"))
    text.append(f"--ansys-version          : {requested}")
    text.append(f"Session flags            : ON_CI ({ON_CI})")
    text.append(f"Platform                 : {sys.platform}")

    # --- Relevant environment variables (only shown when set) ---
    watched_env_vars = [
        # gRPC / remote session
        "PYMECHANICAL_START_INSTANCE",
        "PYMECHANICAL_PORT",
        "PYMECHANICAL_IP",
        "ANSYS_GRPC_CERTIFICATES",
        # Embedding
        "PYMECHANICAL_EMBEDDING",
        "PYMECHANICAL_EXPLICIT_INTERFACE",
        "ANSYS_MECHANICAL_EMBEDDING_SUPPORT_OLD_VERSIONS",
        # Solve / misc
        "NUM_CORES",
    ]
    env_lines = [f"{k}='{os.environ[k]}'" for k in watched_env_vars if k in os.environ]
    if env_lines:
        text.append(" Environment variables ".center(width, "-"))
        text.append(", ".join(env_lines))
    text.append("-" * width)
    return "\n".join(text)


# Markers for tests that need something beyond a plain Python environment
# (a Mechanical installation, a running Mechanical server, or a fresh virtual
# environment). A plain ``pytest`` run skips these, so it only runs tests that
# work without Mechanical. Select them explicitly with ``-m`` or ``-k``.
HEAVY_MARKERS = (
    "embedding",
    "embedding_scripts",
    "python_env",
    "remote_session_launch",
    "remote_session_connect",
)


def _default_skip_reason(item):
    """Return a skip reason if ``item`` needs a marker that was not selected."""
    for name in HEAVY_MARKERS:
        if item.get_closest_marker(name):
            return f"{name} not selected for pytest run (`pytest -m {name}`). Skip by default"
    return None


def _needs_host(item) -> bool:
    """Whether ``item`` needs the real Mechanical installation, server, or environment."""
    return any(item.get_closest_marker(name) for name in HEAVY_MARKERS)


# Environment variables that tell PyMechanical where Mechanical is, or which
# server to connect to. CI sets the PYMECHANICAL_* ones for the whole workflow.
_HOST_MECHANICAL_ENV = ("PYMECHANICAL_START_INSTANCE", "PYMECHANICAL_PORT", "PYMECHANICAL_IP")


@pytest.fixture(autouse=True)
def isolate_from_host(request, monkeypatch, tmp_path_factory):
    """Run tests without a heavy marker as if Mechanical were not installed.

    Tests without a heavy marker (see ``HEAVY_MARKERS``) must behave the same on a
    developer machine with several Mechanical versions and on a CI runner with
    none. For those tests:

    - No installation is found: ``AWP_ROOT*`` variables are removed and the
      ``ansys-tools-path`` locators find nothing (including a saved path).
    - Server settings (``PYMECHANICAL_PORT`` and similar) are removed.
    - The user profile (``HOME``, ``USERPROFILE``, ``APPDATA``, ``LOCALAPPDATA``)
      is an empty temporary folder, so nothing is read from or written to the
      real one.

    Tests that need an installation request the ``fake_mechanical_install`` fixture.
    Tests with a heavy marker see the real machine.
    """
    if _needs_host(request.node):
        return

    for key in [key for key in os.environ if key.startswith("AWP_ROOT")]:
        monkeypatch.delenv(key)
    for key in _HOST_MECHANICAL_ENV:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(atp, "get_mechanical_path", lambda *args, **kwargs: None)
    monkeypatch.setattr(atp, "find_mechanical", lambda *args, **kwargs: ("", ""))

    home = tmp_path_factory.mktemp("home")
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(home))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))


@pytest.fixture
def fake_mechanical_install(monkeypatch, tmp_path_factory):
    """Return a function that creates a fake Mechanical installation for the test.

    No Mechanical is needed: this only creates folders. Use it in tests without a
    heavy marker, which otherwise see no installation at all (see
    ``isolate_from_host``), to test code that looks an installation up.

    ``fake_mechanical_install(version, service_pack=None)`` creates an
    installation folder for ``version`` (with ``builddate.txt`` naming
    ``service_pack``, if given), points ``AWP_ROOT<version>`` at it, makes the
    ``ansys-tools-path`` locator return its executable, and returns the
    ``Installation``. Calling it again adds another installation; the locator
    returns the latest one.
    """
    installations = {}

    def locate(allow_input=False, version=None):
        if not installations:
            return None
        found = installations.get(version) or installations[max(installations)]
        return str(found.executable)

    def install(version: int, service_pack: int | None = None) -> _installation.Installation:
        root = tmp_path_factory.mktemp("ansys_inc") / f"v{version}"
        root.mkdir()
        build = f"Build {version}"
        if service_pack is not None:
            build += f" SP{service_pack:02d}"
        (root / "builddate.txt").write_text(build + "\n", encoding="utf-8")

        installation = _installation.Installation(version, root)
        installations[version] = installation
        monkeypatch.setenv(f"AWP_ROOT{version}", str(root))
        monkeypatch.setattr(atp, "get_mechanical_path", locate)
        return installation

    return install


def _version_skip_reason(item, ansys_version: int):
    """Return a skip reason if ``item`` is not valid for ``ansys_version``."""
    minimum = item.get_closest_marker("minimum_version")
    if minimum is not None and ansys_version < minimum.args[0]:
        return f"Requires ansys-version greater than or equal to {minimum.args[0]}."

    # For example, @pytest.mark.version_range(241, 251)
    version_range = item.get_closest_marker("version_range")
    if version_range is not None:
        low, high = version_range.args
        if not low <= ansys_version <= high:
            return f"Requires ansys-version in the range {low} to {high}."
    return None


def _platform_skip_reason(item):
    """Return a skip reason if ``item`` cannot run on this platform."""
    if item.get_closest_marker("windows_only") and sys.platform != "win32":
        return "Test requires Windows platform."
    if item.get_closest_marker("linux_only") and not sys.platform.startswith("linux"):
        return "Test requires Linux platform."
    return None


# Markers whose tests start Mechanical from the local installation, so the
# version must be installed. ``remote_session_connect`` connects to a server that
# is already running, and ``python_env`` only creates a virtual environment.
_STARTS_MECHANICAL = ("embedding", "embedding_scripts", "remote_session_launch")

# The Mechanical version this run uses, once resolved during collection.
_RESOLVED_VERSION = pytest.StashKey[str]()


def _installed_versions() -> list[int]:
    """Return the Mechanical versions installed on this machine, newest first."""
    versions = set(_installation.installed())
    located = _installation.find(prefer_locator=True)
    if located is not None:
        versions.add(located.version)
    return sorted(versions, reverse=True)


def _resolve_ansys_version(config, items) -> str:
    """Return the Mechanical version for this run, and check it is installed.

    - ``--ansys-version`` given: that version.
    - Otherwise, if a test that starts Mechanical will run: the installed version
      (the one PyMechanical finds by default, so the same as a user would get).
    - Otherwise: ``DEFAULT_ANSYS_VERSION``, the latest supported version.

    If a test that starts Mechanical will run, the version must be installed.
    Otherwise the run stops with one error, instead of every test failing.
    """
    requested = config.getoption("--ansys-version")
    starts_mechanical = any(
        item.get_closest_marker(name) for item in items for name in _STARTS_MECHANICAL
    )
    if not starts_mechanical:
        return requested or str(DEFAULT_ANSYS_VERSION)

    if requested is None:
        located = _installation.find(prefer_locator=True)
        if located is None:
            raise pytest.UsageError(
                "The selected tests start Mechanical, but no installation was found. "
                "Set AWP_ROOT<version> (for example AWP_ROOT261) or pass --ansys-version."
            )
        return str(located.version)

    if int(requested) not in _installed_versions():
        found = ", ".join(map(str, _installed_versions())) or "none"
        raise pytest.UsageError(
            f"--ansys-version {requested} is not installed, but the selected tests start "
            f"Mechanical. Installed versions: {found}. Set AWP_ROOT{requested} or pass "
            "one of the installed versions."
        )
    return requested


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    """Skip tests whose requirements are not met by this pytest run.

    Runs after pytest has removed the tests that ``-m`` and ``-k`` deselect, so
    ``items`` holds only the tests that will run.

    Markers are matched with ``get_closest_marker``, not ``item.keywords``.
    ``item.keywords`` also holds the names of the folders a test lives in, so a
    keyword check for ``embedding`` matches every test under ``tests/embedding``.
    """
    apply_default_skips = not (config.option.keyword or config.option.markexpr)
    selected = [item for item in items if not (apply_default_skips and _default_skip_reason(item))]
    config.option.ansys_version = _resolve_ansys_version(config, selected)
    config.stash[_RESOLVED_VERSION] = config.option.ansys_version
    ansys_version = int(config.option.ansys_version)

    for item in items:
        reasons = (
            _default_skip_reason(item) if apply_default_skips else None,
            _version_skip_reason(item, ansys_version),
            _platform_skip_reason(item),
        )
        reason = next((r for r in reasons if r), None)
        if reason:
            item.add_marker(pytest.mark.skip(reason=reason))


def pytest_terminal_summary(terminalreporter, config):
    """Show the Mechanical version the run used."""
    version = config.stash.get(_RESOLVED_VERSION, None)
    if version is not None:
        terminalreporter.write_line(f"Ansys Mechanical version: {version}")


@pytest.fixture()
def assets():
    """Return the test assets folder.

    # TODO : share this with the mechanical remote tests.
    """
    root_folder = pathlib.Path(__file__).parent
    return root_folder / "assets"


def ensure_embedding() -> None:
    """Ensure that embedding is available."""
    from ansys.mechanical.core import HAS_EMBEDDING

    if not HAS_EMBEDDING:
        raise Exception("Cannot run embedded tests if Mechanical embedding is not installed")


def start_embedding_app(version, pytestconfig) -> datetime.timedelta:
    """Start the embedded Mechanical application."""
    import logging

    from ansys.mechanical.core import App
    from ansys.mechanical.core.embedding.logger import Configuration

    global EMBEDDED_APP
    ensure_embedding()
    start = datetime.datetime.now()

    config = AddinConfiguration(pytestconfig.getoption("addin_configuration"))

    _log_level_str = pytestconfig.getoption("--log-embedding", default=None)
    if _log_level_str is not None:
        _log_level = getattr(logging, _log_level_str.upper())
        Configuration.configure(level=_log_level, to_stdout=True)

    EMBEDDED_APP = App(version=int(version))
    assert not EMBEDDED_APP.readonly, (
        "Can't run test cases, Mechanical is in readonly mode! Check license configuration."
    )
    startup_time = (datetime.datetime.now() - start).total_seconds()
    num_cores = os.environ.get("NUM_CORES", None)
    if num_cores is not None:
        config = EMBEDDED_APP.ExtAPI.Application.SolveConfigurations["My Computer"]
        config.SolveProcessSettings.MaxNumberOfCores = int(num_cores)
    return startup_time


EMBEDDED_APP = None


@pytest.fixture(scope="session")
def embedded_app(pytestconfig, request):
    """Fixture that creates an embedded Mechanical application."""
    global EMBEDDED_APP
    startup_time = start_embedding_app(pytestconfig.getoption("ansys_version"), pytestconfig)
    terminal_reporter = request.config.pluginmanager.getplugin("terminalreporter")
    if terminal_reporter is not None:
        terminal_reporter.write_line(f"\t{startup_time}\tStarting Mechanical")
    yield EMBEDDED_APP
    EMBEDDED_APP._dispose()


@pytest.fixture(autouse=True)
def make_app_reset(request):
    """Fixture that resets the embedded Mechanical application before each embedding test.

    Only tests with the ``embedding`` marker use the embedded app. Other tests in
    the same run (for example ``-m "embedding or cli"``) are left alone, so they
    don't pay for ``app.new()`` or call Mechanical inside ``isolate_from_host``.
    """
    global EMBEDDED_APP
    if EMBEDDED_APP is None or not request.node.get_closest_marker("embedding"):
        # embedded app was not started, or this test doesn't use it
        return
    terminal_reporter = request.config.pluginmanager.getplugin("terminalreporter")
    if terminal_reporter is not None:
        terminal_reporter.write_line(f"starting test {request.function.__name__} - file new")
    EMBEDDED_APP.new()


# set to True if you want to see all the subprocess stdout/stderr
_PRINT_SUBPROCESS_OUTPUT_TO_CONSOLE = False


@pytest.fixture()
def run_subprocess(pytestconfig):
    """Return a function that runs a subprocess with the given args and env."""
    version = pytestconfig.getoption("ansys_version")

    def func(args, env=None, check: bool = None):
        if check is None:
            check = True
            if os.name != "nt":
                if int(version) < 251:
                    check = False
        process, output = ansys.mechanical.core.run._run(
            args, env, check, _PRINT_SUBPROCESS_OUTPUT_TO_CONSOLE
        )
        # process, stdout, stderr
        return process, output[0], output[1]

    return func


@pytest.fixture(scope="session")
def rootdir():
    """Return the root directory of the local clone of the PyMechanical GitHub repository."""
    base = pathlib.Path(__file__).parent
    yield base.parent


@pytest.fixture()
def disable_cli():
    """Disable command line interface."""
    ansys.mechanical.core.run.DRY_RUN = True
    yield
    ansys.mechanical.core.run.DRY_RUN = False


@pytest.fixture()
def test_env():
    """Create a virtual environment scoped to the test."""
    venv_name = "test_env"

    base = pathlib.Path(__file__).parent

    if "win" in sys.platform:
        exe_dir = "Scripts"
        exe_name = "python.exe"
    else:
        exe_dir = "bin"
        exe_name = "python"

    venv_dir = base / f".{venv_name}"
    venv_bin = venv_dir / exe_dir
    python_exe = venv_bin / exe_name
    # Set up path to use the virtual environment
    env_copy = os.environ.copy()
    env_copy["PATH"] = str(venv_bin) + os.pathsep + os.environ.get("PATH", "")

    # object describing the python environment
    class TestEnv:
        # environment variable needed to run inside the environment
        env = env_copy
        # python executable inside the environment
        python = str(python_exe)

    test_env_object = TestEnv()

    # Create virtual environment
    subprocess.run([sys.executable, "-m", "venv", venv_dir], env=env_copy)
    # print(f"created virtual environment in {venv_dir}")

    # Upgrade pip
    cmdline = [test_env_object.python, "-m", "pip", "install", "-U", "pip"]
    subprocess.check_call(cmdline, env=test_env_object.env)

    yield test_env_object

    # print(f"\ndeleting virtual environment in {venv_dir}")
    shutil.rmtree(venv_dir)
    # print(f"deleted virtual environment in {venv_dir}\n")


@pytest.fixture(scope="session")
def graphics_test_mechdb_file():
    """Download mechdb files for graphics export test."""
    mechdb_file = download_file("graphics_test.mechdb", "pymechanical", "test_files")
    yield mechdb_file


def launch_mechanical_instance(cleanup_on_exit=False):
    """Launch a new Mechanical instance."""
    print("launching mechanical instance")
    if os.name != "nt":
        # on linux, and container start with insecure mode for testing
        return pymechanical.launch_mechanical(
            allow_input=False,
            verbose_mechanical=True,
            cleanup_on_exit=cleanup_on_exit,
            log_mechanical="pymechanical_log.txt",
            host="0.0.0.0",
            transport_mode="insecure",
        )
    return pymechanical.launch_mechanical(
        allow_input=False,
        verbose_mechanical=True,
        cleanup_on_exit=cleanup_on_exit,
        log_mechanical="pymechanical_log.txt",
    )


def connect_to_mechanical_instance(port=None, clear_on_connect=False):
    """Connect to an existing Mechanical instance.

    For local instances, don't pass an IP (defaults to 127.0.0.1).
    This ensures proper connection regardless of hostname resolution issues
    on systems with WSL/Docker Desktop installed.

    If you need to connect to a remote/container instance, pass an explicit IP.
    """
    print("connecting to a existing mechanical instance")

    # Don't pass hostname - let it default to 127.0.0.1 for local connections.
    # On WSL/Docker systems, hostname can resolve to bridge IPs (e.g., 172.28.0.1)
    # which are not routable for locally-launched Mechanical instances.
    # For remote/container scenarios, an explicit IP should be passed by the caller.
    connection_options = {
        "port": port,
        "clear_on_connect": clear_on_connect,
        "cleanup_on_exit": False,
    }
    if os.name != "nt":
        certs_dir = os.environ.get("ANSYS_GRPC_CERTIFICATES")
        if certs_dir:
            connection_options["certs_dir"] = certs_dir
            connection_options["transport_mode"] = "mtls"
        else:
            connection_options["transport_mode"] = "insecure"
    mechanical = pymechanical.connect_to_mechanical(**connection_options)
    return mechanical


def launch_rpc_embedded_server(port: int, version: int, server_script: str):
    """Start the server as a subprocess using `port`."""
    env_copy = os.environ.copy()
    p = subprocess.Popen([sys.executable, server_script, str(port), str(version)], env=env_copy)
    return p


def connect_rpc_embedded_server(port: int):
    """Connect to the rpc server."""
    from ansys.mechanical.core.embedding.rpc.client import Client

    client = Client("localhost", port)
    return client


def _launch_mechanical_rpyc_server(rootdir: str, version: int):
    """Start rpyc server process, return the process object."""
    from ansys.mechanical.core.embedding.rpc.utils import get_free_port

    server_py = Path(rootdir) / "tests" / "scripts" / "rpc_server_embedded.py"
    port = get_free_port()
    embedded_server = launch_rpc_embedded_server(
        port=port, version=version, server_script=server_py
    )
    return embedded_server, port


def _get_mechanical_server():
    """Get a mechanical server, either by connecting or launching."""
    if not pymechanical.mechanical.get_start_instance():
        mechanical = connect_to_mechanical_instance()
    else:
        mechanical = launch_mechanical_instance()
    return mechanical


def _stop_python_server(mechanical, server_process):
    """Stop the python rpc server process."""
    mechanical.exit()
    start_time = time.time()
    while server_process.poll() is None:
        if time.time() - start_time > 10:
            try:
                server_process.terminate()
                server_process.wait()
            except subprocess.TimeoutExpired:
                server_process.kill()
            break
        time.sleep(0.5)


def _stop_mechanical_server(mechanical):
    """Stop the mechanical server."""
    assert "Ansys Mechanical" in str(mechanical)
    if pymechanical.mechanical.get_start_instance():
        print("get_start_instance() returned True. Exiting mechanical.")
        mechanical.exit(force=True)
        assert mechanical.exited
        assert "Mechanical exited" in str(mechanical)
        with pytest.raises(MechanicalExitedError):
            mechanical.run_python_script("3+4")


@pytest.fixture(scope="session")
def mechanical_session(pytestconfig, rootdir):
    """Fixture that creates a Mechanical instance for the session."""
    print("Mechanical session fixture")
    is_python_server = pytestconfig.getoption("remote_server_type") == "rpyc"
    version = int(pytestconfig.getoption("ansys_version"))
    if is_python_server:
        print("Mechanical session fixture - starting subprocess")
        server_process, port = _launch_mechanical_rpyc_server(rootdir, version)
        print(f"connecting to {port}")
        mechanical = connect_rpc_embedded_server(port=port)
    else:
        server_process = None
        mechanical = _get_mechanical_server()

    print("Yielding server")
    yield (mechanical, server_process)
    print("Stopping server")
    if is_python_server:
        _stop_python_server(mechanical, server_process)
    else:
        _stop_mechanical_server(mechanical)
    print("mechanical rpc session fixture exited cleanly")


@pytest.fixture()
def mechanical(request, printer, mechanical_session):
    """Fixture that creates a Mechanical instance for a test."""
    mechanical, server_process = mechanical_session
    if server_process is not None:
        ret = server_process.poll()
        if ret is not None:
            raise Exception(f"The server process has terminated with error code {ret}")
    assert mechanical.is_alive, "The server process has not terminated but connection has been lost"
    yield mechanical


# used only once
@pytest.fixture(scope="function")
def mechanical_meshing():
    """Fixture that creates a Mechanical instance in meshing mode."""
    print("current working directory: ", Path.cwd())
    if os.name != "nt":
        # on linux, always cleanup to avoid orphaned processes
        mechanical_meshing = pymechanical.launch_mechanical(
            additional_switches=["-AppModeMesh"],
            additional_envs=dict(ENV_VARIABLE="1"),
            verbose_mechanical=True,
            cleanup_on_exit=True,
            transport_mode="insecure",
        )
    else:
        mechanical_meshing = pymechanical.launch_mechanical(
            additional_switches=["-AppModeMesh"],
            additional_envs=dict(ENV_VARIABLE="1"),
            verbose_mechanical=True,
            cleanup_on_exit=False,
        )

    print(mechanical_meshing)
    yield mechanical_meshing

    mechanical_meshing.exit(force=True)


# used only once
@pytest.fixture(scope="function")
def mechanical_result():
    """Fixture that creates a Mechanical instance in result mode."""
    print("current working directory: ", Path.cwd())
    if os.name != "nt":
        # on linux, always cleanup to avoid orphaned processes
        mechanical_result = pymechanical.launch_mechanical(
            additional_switches=["-AppModeRest"],
            verbose_mechanical=True,
            transport_mode="insecure",
        )
    else:
        mechanical_result = pymechanical.launch_mechanical(
            additional_switches=["-AppModeRest"], verbose_mechanical=True
        )

    print(mechanical_result)
    yield mechanical_result

    mechanical_result.exit(force=True)


@pytest.fixture(scope="session")
def mechanical_pool():
    """Fixture that creates a local pool of Mechanical instances."""
    if not pymechanical.mechanical.get_start_instance():
        return None

    path = atp.get_mechanical_path()

    exec_file = path
    instances_count = 2

    if os.name != "nt":
        pool = LocalMechanicalPool(instances_count, exec_file=exec_file, transport_mode="insecure")
    else:
        pool = LocalMechanicalPool(instances_count, exec_file=exec_file)

    print(pool)
    assert len(pool.ports) == instances_count

    instance, index = pool.next_available(return_index=True)
    assert index == 0

    instance = pool.next_available()
    assert instance is not None

    assert pool[0] is not None
    assert pool[1] is not None

    yield pool

    assert f"Mechanical pool with {instances_count} active instances" in str(pool)
    pool.exit(block=True)


def pytest_addoption(parser):
    """Add command line options for pytest."""
    parser.addoption(
        "--ansys-version",
        default=None,
        help=(
            "Mechanical version the tests target. When omitted: the installed version "
            "if the selected tests start Mechanical, otherwise the latest supported "
            f"version ({DEFAULT_ANSYS_VERSION}). Tests that start Mechanical need this "
            "version to be installed."
        ),
    )

    # parser.addoption("--debugging", action="store_true")
    parser.addoption(
        "--log-embedding",
        default=None,
        choices=["debug", "info", "warning", "error"],
        help=(
            "Set the embedding log level written to stdout. "
            "Choices: debug, info, warning, error. "
            "When omitted, embedding logging is not configured by the test suite."
        ),
    )
    parser.addoption("--addin-configuration", default="Mechanical")
    parser.addoption(
        "--remote-server-type",
        default="grpc",
        help="Specify RPC protocol",
        choices=["grpc", "rpyc"],
    )
