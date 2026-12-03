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

"""Decide how a gRPC client and server talk to each other, in one place."""

from collections.abc import Mapping
from dataclasses import dataclass
import os

from ansys.mechanical.core import _installation
from ansys.mechanical.core.errors import VersionError
from ansys.mechanical.core.misc import get_service_pack_message

_CERTS_ENV_VAR = "ANSYS_GRPC_CERTIFICATES"
_DEFAULT_CERTS_DIR = "certs"
_LOOPBACK_IP = "127.0.0.1"
_DOCS_URL = (
    "https://mechanical.docs.pyansys.com/version/stable/user_guide/remote_session/"
    "grpc_security.html"
)

LOOPBACK_HOSTS = (_LOOPBACK_IP, "localhost")
"""Hosts that always mean this machine."""


@dataclass(frozen=True)
class Transport:
    """Provides the transport mode, certificate directory, and host of a gRPC connection.

    The server binds to :attr:`host` and the client connects to :attr:`connect_host`,
    so both sides agree. Build it with :func:`resolve`.

    Examples
    --------
    >>> transport = Transport("mtls", "certs", "localhost")
    >>> transport.connect_host
    'localhost'
    """

    mode: str
    certs_dir: str
    host: str

    @property
    def connect_host(self) -> str:
        """Host the client connects to.

        ``0.0.0.0`` becomes ``127.0.0.1``, and so does ``localhost`` in ``wnua``
        mode, which needs IPv4.

        Raises
        ------
        RuntimeError
            If the mode is ``wnua`` and the host isn't this machine.

        Examples
        --------
        >>> Transport("wnua", "certs", "localhost").connect_host
        '127.0.0.1'
        >>> Transport("insecure", "certs", "0.0.0.0").connect_host
        '127.0.0.1'
        """
        host = _LOOPBACK_IP if self.host == "0.0.0.0" else self.host  # nosec B104
        if self.mode != "wnua":
            return host
        if host not in LOOPBACK_HOSTS:
            raise RuntimeError("WNUA is only valid on local communications")
        return _LOOPBACK_IP


def resolve(
    transport_mode: str | None = None,
    certs_dir: str | None = None,
    host: str | None = None,
    installation: _installation.Installation | None = None,
    environ: Mapping[str, str] | None = None,
) -> Transport:
    """Resolve the transport a gRPC connection uses.

    Each value left as ``None`` gets a default, in this order:

    1. The mode is ``mtls`` on Linux and ``wnua`` on Windows.
    2. In ``mtls`` mode, the certificate directory comes from the
       ``ANSYS_GRPC_CERTIFICATES`` variable. On Windows, only the user-level
       variable is read. Otherwise, or if the variable isn't set, it's ``certs``.
    3. The host is ``localhost`` in ``mtls`` mode, to match the certificate name,
       and ``127.0.0.1`` otherwise.

    Resolving an already resolved transport returns it unchanged.

    Parameters
    ----------
    transport_mode : str, default: None
        Requested mode: ``"insecure"``, ``"mtls"``, or ``"wnua"``. The case is ignored.
    certs_dir : str, default: None
        Requested certificate directory.
    host : str, default: None
        Requested host.
    installation : Installation, default: None
        Installation being launched. When given, a secure mode is checked against
        :attr:`Installation.secure_grpc
        <ansys.mechanical.core._installation.Installation.secure_grpc>`.
        When connecting only, the server's installation is unknown and nothing is checked.
    environ : Mapping[str, str], default: None
        Environment to read ``ANSYS_GRPC_CERTIFICATES`` from. ``None`` reads the
        user-level variable on Windows and ``os.environ`` on Linux.

    Returns
    -------
    Transport
        Resolved transport.

    Raises
    ------
    VersionError
        If a secure mode is requested for an installation that doesn't support it.

    Examples
    --------
    >>> resolve("MTLS", environ={"ANSYS_GRPC_CERTIFICATES": "/certs"})
    Transport(mode='mtls', certs_dir='/certs', host='localhost')
    >>> resolve("insecure")
    Transport(mode='insecure', certs_dir='certs', host='127.0.0.1')
    """
    if transport_mode is None:
        mode = "wnua" if os.name == "nt" else "mtls"
    else:
        mode = transport_mode.lower()

    if installation is not None:
        _check_supported(mode, installation)

    if certs_dir is None:
        certs_dir = _DEFAULT_CERTS_DIR
        if mode == "mtls":
            certs_dir = _certs_dir_from_environment(environ) or _DEFAULT_CERTS_DIR

    if host is None:
        host = "localhost" if mode == "mtls" else _LOOPBACK_IP

    return Transport(mode, certs_dir, host)


def _check_supported(mode: str, installation: _installation.Installation) -> None:
    if mode == "insecure" or installation.secure_grpc:
        return
    raise VersionError(
        f"Mechanical version {installation.version} does not support secure transport modes. "
        f"{get_service_pack_message(installation.version)}"
        f" Please refer to the documentation for more details. {_DOCS_URL}"
    )


def _certs_dir_from_environment(environ: Mapping[str, str] | None) -> str | None:
    if environ is not None:
        return environ.get(_CERTS_ENV_VAR)
    if os.name != "nt":
        return os.environ.get(_CERTS_ENV_VAR)
    try:  # On Windows, only the user-level variable is trusted.
        import winreg
    except ImportError:  # pragma: no cover
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, _CERTS_ENV_VAR)
            return value
    except FileNotFoundError:
        return None
