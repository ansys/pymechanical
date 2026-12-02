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

"""Tests for resolving the gRPC transport of a client and server."""

import pytest

from ansys.mechanical.core import _transport, mechanical
from ansys.mechanical.core._installation import Installation
from ansys.mechanical.core.errors import VersionError

_CERTS = {"ANSYS_GRPC_CERTIFICATES": "/env/certs"}


def _installation(tmp_path, version, builddate):
    root = tmp_path / f"v{version}"
    root.mkdir()
    (root / "builddate.txt").write_text(builddate, encoding="utf-8")
    return Installation(version, root)


@pytest.mark.remote_session_launch
@pytest.mark.parametrize("os_name, expected", [("nt", "wnua"), ("posix", "mtls")])
def test_resolve_defaults_mode_per_os(monkeypatch, os_name, expected):
    """Test that the mode defaults to wnua on Windows and mtls on Linux."""
    monkeypatch.setattr(_transport.os, "name", os_name)

    assert _transport.resolve(environ={}).mode == expected


@pytest.mark.remote_session_launch
def test_resolve_lowercases_mode():
    """Test that the requested mode is normalised to lower case."""
    assert _transport.resolve("INSECURE").mode == "insecure"


@pytest.mark.remote_session_launch
def test_resolve_reads_certs_dir_from_environment_for_default_mode(monkeypatch):
    """Test that a default mtls mode reads the certificate variable.

    Before, the certs dir was resolved while the mode was still ``None``, so the
    variable was ignored by ``close_all_local_instances`` and ``connect_to_mechanical``.
    """
    monkeypatch.setattr(_transport.os, "name", "posix")

    assert _transport.resolve(environ=_CERTS).certs_dir == "/env/certs"


@pytest.mark.remote_session_launch
@pytest.mark.parametrize(
    "mode, certs_dir, expected",
    [
        ("mtls", None, "/env/certs"),
        ("mtls", "mine", "mine"),
        ("insecure", None, "certs"),
    ],
)
def test_resolve_certs_dir(mode, certs_dir, expected):
    """Test that only mtls reads the variable, and an explicit directory wins."""
    assert _transport.resolve(mode, certs_dir, environ=_CERTS).certs_dir == expected


@pytest.mark.remote_session_launch
def test_resolve_falls_back_to_default_certs_dir():
    """Test that mtls uses ``certs`` when the variable isn't set."""
    assert _transport.resolve("mtls", environ={}).certs_dir == "certs"


@pytest.mark.remote_session_launch
@pytest.mark.parametrize(
    "mode, host, expected",
    [
        ("mtls", None, "localhost"),
        ("wnua", None, "127.0.0.1"),
        ("insecure", None, "127.0.0.1"),
        ("mtls", "127.0.0.1", "127.0.0.1"),  # an explicit host is kept
    ],
)
def test_resolve_host(mode, host, expected):
    """Test that the default host follows the resolved mode, and explicit hosts are kept."""
    assert _transport.resolve(mode, host=host, environ={}).host == expected


@pytest.mark.remote_session_launch
def test_resolve_default_mtls_host_is_localhost(monkeypatch):
    """Test that a default mode on Linux gives the mtls host.

    Before, the host was chosen before the mode default, so the client used
    ``127.0.0.1`` while the server bound ``localhost``.
    """
    monkeypatch.setattr(_transport.os, "name", "posix")

    assert _transport.resolve(environ={}).host == "localhost"


@pytest.mark.remote_session_launch
def test_resolve_is_idempotent():
    """Test that resolving a resolved transport returns it unchanged."""
    transport = _transport.resolve("mtls", environ=_CERTS)

    again = _transport.resolve(transport.mode, transport.certs_dir, transport.host, environ={})

    assert again == transport


@pytest.mark.remote_session_launch
def test_resolve_rejects_secure_mode_without_service_pack(tmp_path):
    """Test that a secure mode raises for an installation without the service pack."""
    installation = _installation(tmp_path, 252, "2025 R2\n")

    with pytest.raises(VersionError, match="does not support secure transport modes"):
        _transport.resolve("wnua", installation=installation)


@pytest.mark.remote_session_launch
@pytest.mark.parametrize("mode, builddate", [("insecure", "2025 R2\n"), ("wnua", "2025 R2 SP03\n")])
def test_resolve_accepts_supported_mode(tmp_path, mode, builddate):
    """Test that insecure always passes, and secure modes pass with the service pack."""
    installation = _installation(tmp_path, 252, builddate)

    assert _transport.resolve(mode, installation=installation).mode == mode


@pytest.mark.remote_session_launch
@pytest.mark.parametrize(
    "mode, host, expected",
    [
        ("wnua", "localhost", "127.0.0.1"),
        ("wnua", "0.0.0.0", "127.0.0.1"),  # rejected before
        ("insecure", "0.0.0.0", "127.0.0.1"),
        ("mtls", "localhost", "localhost"),
        ("insecure", "192.168.1.30", "192.168.1.30"),
    ],
)
def test_connect_host(mode, host, expected):
    """Test the host the client connects to."""
    assert _transport.Transport(mode, "certs", host).connect_host == expected


@pytest.mark.remote_session_launch
def test_connect_host_rejects_remote_wnua():
    """Test that wnua refuses a remote host."""
    with pytest.raises(RuntimeError, match="only valid on local"):
        _ = _transport.Transport("wnua", "certs", "192.168.1.30").connect_host


@pytest.fixture
def offline_client(monkeypatch):
    """Build ``Mechanical`` clients without opening a channel or connecting."""
    monkeypatch.setattr(mechanical.Mechanical, "_create_channel", lambda self: object())
    monkeypatch.setattr(mechanical.Mechanical, "_multi_connect", lambda self, **_: None)
    monkeypatch.setattr(mechanical.Mechanical, "name", "offline")
    clients = []
    yield lambda **kwargs: clients.append(mechanical.Mechanical(**kwargs)) or clients[-1]
    for client in clients:
        mechanical.LOG.remove_instance_logger(client.name)


@pytest.mark.remote_session_launch
def test_client_keeps_resolved_certs_dir(offline_client, monkeypatch):
    """Test that the client keeps the certificate directory it resolved.

    Before, ``Mechanical.__init__`` overwrote the resolved directory with the raw argument.
    """
    monkeypatch.setattr(_transport, "_certs_dir_from_environment", lambda _env: "/env/certs")

    client = offline_client(port=10000, transport_mode="mtls")

    assert client._certs_dir == "/env/certs"
    assert client._transport == _transport.Transport("mtls", "/env/certs", "localhost")


@pytest.mark.remote_session_launch
def test_client_relaunches_with_its_transport(offline_client, monkeypatch):
    """Test that ``launch()`` restarts the server with the client's resolved transport."""
    monkeypatch.setattr(_transport, "_certs_dir_from_environment", lambda _env: "/env/certs")
    client = offline_client(port=10000, transport_mode="mtls", local=True)
    client._cleanup_on_exit = False
    client._start_param["exec_file"] = "AnsysWBU.exe"
    calls = {}
    monkeypatch.setattr(mechanical, "launch_grpc", lambda **kwargs: calls.update(kwargs) or 10001)
    monkeypatch.setattr(mechanical.Mechanical, "_connect", lambda self, port: None)

    client.launch()

    assert (calls["transport_mode"], calls["certs_dir"], calls["host"]) == (
        "mtls",
        "/env/certs",
        "localhost",
    )


@pytest.mark.remote_session_launch
def test_launch_grpc_rejects_unsupported_mode_before_taking_a_port(tmp_path, monkeypatch):
    """Test that ``launch_grpc`` checks the mode before reserving a port."""
    root = tmp_path / "v252"
    exe = root / "aisol" / "bin" / "winx64" / "AnsysWBU.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    (root / "builddate.txt").write_text("2025 R2\n", encoding="utf-8")
    ports = []
    monkeypatch.setattr(mechanical.pymechanical, "LOCAL_PORTS", ports)

    with pytest.raises(VersionError):
        mechanical.launch_grpc(exec_file=str(exe), transport_mode="wnua")

    assert ports == []
