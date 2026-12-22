.. _grpc_security:

Secure gRPC connections
=======================

Use mTLS or WNUA to secure a remote session. Insecure mode does not encrypt the connection.

.. _grpc_security_version_requirements:

Version and service pack requirements
-------------------------------------

PyMechanical (``ansys-mechanical-core``) 0.12.0 introduced the ``transport_mode``
parameter. See :ref:`ref_version_support` to find a package version that supports
both your Python and Mechanical versions.

For example, with Mechanical 2025 R1 and Python 3.11, use PyMechanical 0.12.12.
With Python 3.12 to 3.14, you can use PyMechanical 0.13.5. In both cases,
secure connections require Mechanical 2025 R1 SP04 or later.

Your operating system and Mechanical service pack determine which modes you can use.
WNUA is the default on Windows. mTLS is the default on Linux.

.. |yes| replace:: :octicon:`check-circle-fill;1.2em;sd-text-success`
.. |no| replace:: :octicon:`x-circle-fill;1.2em;sd-text-danger`

|yes| Available. |no| Unavailable. Insecure mode works on both platforms.

.. csv-table::
   :header: Ansys Mechanical, Service pack, Insecure, WNUA (Windows), mTLS (Windows), mTLS (Linux)
   :stub-columns: 1
   :class: sd-text-center

   2027 R1 (271), All,             |yes|, |yes|, |yes|, |yes|
   2026 R1 (261), All,             |yes|, |yes|, |yes|, |yes|
   2025 R2 (252), SP03 or later,   |yes|, |yes|, |yes|, |yes|
   2025 R2 (252), Before SP03,     |yes|, |no|,  |no|,  |no|
   2025 R1 (251), SP04 or later,   |yes|, |yes|, |yes|, |yes|
   2025 R1 (251), Before SP04,     |yes|, |no|,  |no|,  |no|

.. note::
   - The development version of PyMechanical no longer officially supports Mechanical
     2024 R2 and earlier. Mechanical 2024 R1 and earlier support only insecure mode.
   - If your installation lacks the required service pack, only insecure mode is available.
   - To check your service pack version, look at the ``builddate.txt`` file in your
     Ansys installation directory.

.. warning::
   **Breaking Change**: Version mismatch behavior

   When using ``launch_mechanical()`` without explicitly specifying ``transport_mode``:

   - If you have a **newer version of PyMechanical** with an **older version of Mechanical**
     that doesn't support secure connections, the connection fails.
   - If you have an **older version of PyMechanical** with a **newer version of Mechanical**
     that requires secure connections by default, the connection fails.

   With PyMechanical 0.12.0 or later, set ``transport_mode`` to match the server.
   Earlier clients do not accept this parameter.

   .. code-block:: python

      # For older Mechanical versions (241 or versions without required SP)
      mechanical = launch_mechanical(transport_mode="insecure")

      # For newer Mechanical versions with secure support
      mechanical = launch_mechanical(transport_mode="wnua")  # Windows
      mechanical = launch_mechanical(transport_mode="mtls")  # Linux

Transport modes
---------------

PyMechanical automatically selects the default transport mode based on your platform:

- **Windows**: WNUA (Windows Named User Authentication) - default
- **Linux**: mTLS (Mutual TLS) - default

You can override the default by explicitly specifying ``transport_mode``.

**mTLS (Mutual TLS)** - Recommended for production and default on Linux. Uses certificates for mutual authentication.

.. code-block:: python

   mechanical = launch_mechanical(
       port=10000,
       transport_mode="mtls",
       certs_dir="/path/to/certs"
   )

Certificate directory must contain: ``ca.crt``, ``client.crt``, ``client.key``.
See `PyAnsys mTLS guide <https://tools.docs.pyansys.com/version/stable/user_guide/secure_grpc.html#generating-certificates-for-mtls>`_.

.. note::
   **Environment Variable**: You can set the ``ANSYS_GRPC_CERTIFICATES`` environment variable
   to specify the default certificate directory for mTLS connections:

   - **Windows**: Set as a user-level environment variable only. System-level variables are ignored.
   - **Linux**: Can be set at any level (user or system).

   When this variable is set and ``certs_dir`` is not explicitly specified, PyMechanical uses
   the path from this environment variable.

   Example (Windows PowerShell):

   .. code-block:: powershell

      [System.Environment]::SetEnvironmentVariable('ANSYS_GRPC_CERTIFICATES', 'C:\path\to\certs', 'User')

   Example (Linux):

   .. code-block:: bash

      export ANSYS_GRPC_CERTIFICATES=/path/to/certs

**WNUA (Windows Named User Authentication)** - Windows only, default on Windows.

.. code-block:: python

   mechanical = launch_mechanical(port=10000, transport_mode="wnua")

**Insecure** - No encryption. Not recommended.

.. code-block:: python

   mechanical = launch_mechanical(port=10000, transport_mode="insecure")

CLI usage
---------

.. code-block:: bash

   # Windows with WNUA
   ansys-mechanical --port 10000 --transport-mode wnua

   # Linux with mTLS
   ansys-mechanical --port 10000 --transport-mode mtls --certs-dir /path/to/certs

   # Insecure mode
   ansys-mechanical --port 10000 --transport-mode insecure

If ``--transport-mode`` is not specified, the platform default is used.

Connect to an existing instance
-------------------------------

When connecting to an existing Mechanical instance, the transport mode must match the server's mode.

.. note::
   - **Windows**: Default is WNUA. You can also use mTLS or insecure.
   - **Linux**: Default is mTLS (WNUA is not available). You can also use insecure.
   - If you don't specify ``transport_mode``, the platform default is used.

Use ``launch_mechanical()`` with ``start_instance=False``:

.. code-block:: python

   # Connect with matching transport mode
   mechanical = launch_mechanical(
       start_instance=False,
       ip="127.0.0.1",
       port=10000,
       transport_mode="wnua"  # Must match server mode (Windows only)
   )

Or use the ``connect_to_mechanical()`` convenience function:

.. code-block:: python

   from ansys.mechanical.core import connect_to_mechanical

   # WNUA mode (Windows only, default on Windows)
   mechanical = connect_to_mechanical(
       ip="127.0.0.1",
       port=10000,
       transport_mode="wnua"
   )

   # mTLS mode (cross-platform, default on Linux)
   mechanical = connect_to_mechanical(
       ip="127.0.0.1",
       port=10000,
       transport_mode="mtls",
       certs_dir="/path/to/certs"
   )

   # Insecure mode (cross-platform, for development only)
   mechanical = connect_to_mechanical(
       ip="127.0.0.1",
       port=10000,
       transport_mode="insecure"
   )

Custom gRPC options
-------------------

Use ``grpc_options`` to pass custom channel options for advanced scenarios.

**Common use case**: Certificate hostname mismatch with ``grpc.default_authority``

When connecting via IP but certificate has ``CN=localhost``:

.. code-block:: python

   mechanical = launch_mechanical(
       transport_mode="mtls",
       certs_dir="./certs",
       ip="127.0.0.1",  # Connecting via IP
       grpc_options=[("grpc.default_authority", "localhost")]  # Match certificate CN
   )

**Other options**:

.. code-block:: python

   mechanical = launch_mechanical(
       grpc_options=[
           ("grpc.keepalive_time_ms", 10000),
           ("grpc.keepalive_timeout_ms", 5000),
           ("grpc.http2.max_pings_without_data", 0),
       ]
   )

.. note::
   ``grpc.max_receive_message_length`` is automatically set and cannot be overridden.