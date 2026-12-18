.. _ref_installation:

Installation guide
==================

To use PyMechanical, a licensed copy of Ansys Mechanical must be installed locally.
The installed version determines the available interface and features.
If you have trouble setting up or using PyMechanical,
see :ref:`FAQs <faq>` and :ref:`Known issues and limitations <ref_known_issues_and_limitation>`.

The current development version of PyMechanical officially supports Ansys Mechanical
on Windows and Linux starting with **2025 R1**. Earlier Mechanical releases may still
work, but they fall outside official support for this development version.
See :ref:`ref_version_support` to choose Python and PyMechanical versions for your
Mechanical release.

Install Mechanical
------------------

Mechanical is installed by default from the Ansys standard installer.
When you run the standard installer, look under the **Structures**
heading to verify that the **Mechanical Products** checkbox is selected.
Although options in the standard installer might change, this image provides
a reference:

.. figure:: ../images/unified_install_2026R1.jpg
    :width: 400pt

Install the package
-------------------

.. note::

   These instructions assume you are familiar
   with ``pip`` and the command line. If you are new to them, you should read
   the `Python Packaging User Guide Tutorial on pip <https://packaging.python.org/en/latest/tutorials/installing-packages/>_`
   before proceeding.

The latest ``ansys.mechanical.core`` package supports Python 3.12 through
Python 3.14 on Windows, Linux, and Mac.

You should consider installing PyMechanical in a virtual environment.
For more information, see Python's
`venv -- Creation of virtual environments <https://docs.python.org/3/library/venv.html>`_.

Install the latest package from `PyPi
<https://pypi.org/project/ansys-mechanical-core/>`_ with this command:

.. code-block:: bash

   pip install ansys-mechanical-core

Optional extras
~~~~~~~~~~~~~~~

PyMechanical provides optional extras for additional capabilities:

.. list-table::
   :header-rows: 1
   :widths: 20 50 30

   * - Extra
     - Description
     - Install command
   * - ``graphics``
     - 3D visualization support
     - ``pip install ansys-mechanical-core[graphics]``
   * - ``rpc``
     - Remote procedure call (rpyc) support
     - ``pip install ansys-mechanical-core[rpc]``
   * - ``mcp``
     - AI assistant integration via `PyMechanical-MCP <https://mechanical-mcp.docs.pyansys.com/>`_
     - ``pip install ansys-mechanical-core[mcp]``

Install offline
---------------

If you want to install PyMechanical on a computer without access to the internet,
you can download a wheelhouse archive that corresponds to your
machine architecture from the `Releases page <https://github.com/ansys/pymechanical/releases>`_
of the PyMechanical repository.

Each wheelhouse archive contains all the Python wheels necessary to install
PyMechanical from scratch on Windows and Linux for Python 3.12 through Python 3.14. You can install
a wheelhouse archive on an isolated system with a fresh Python installation or on a
virtual environment.

For example, on Linux with Python 3.12, first unzip the wheelhouse archive.
Then, install it with this code:

.. code-block:: bash

   unzip ansys-mechanical-core-v0.12.dev0-wheelhouse-Linux-3.12 wheelhouse
   pip install ansys-mechanical-core -f wheelhouse --no-index --upgrade --ignore-installed

If you are on Windows with Python 3.12, unzip the ``ansys-mechanical-core-v0.12.dev0-wheelhouse-Windows-3.12``
wheelhouse archive to a ``wheelhouse`` directory and then install it using ``pip`` as
in the preceding example.

Verify your installation
------------------------

To see your PyMechanical version, Python version, platform, and detected
Mechanical installation, run this command:

.. code-block:: console

   ansys-mechanical --info

Verify that PyMechanical can find your Mechanical installation:

.. code:: pycon

   >>> from ansys.tools.common.path import find_mechanical
   >>> find_mechanical()
   ('C:/Program Files/ANSYS Inc/v{mechanical_version}/aisol/bin/winx64/AnsysWBU.exe', 26.1)  # Windows
   ('/usr/ansys_inc/v{mechanical_version}/aisol/.workbench', 26.1) # Linux

   >>> find_mechanical(version={mechanical_version})  # for a specific version

If Ansys is installed in a non-default location, save the path manually:

.. code:: pycon

   >>> from ansys.tools.common.path import save_mechanical_path, get_mechanical_path
   >>> save_mechanical_path("/home/username/ansys_inc/v{mechanical_version}/aisol/.workbench")
   >>> print(get_mechanical_path())
   /home/username/ansys_inc/v{mechanical_version}/aisol/.workbench

Once the installation is found, verify that your chosen mode works:

.. tab-set::

    .. tab-item:: Remote Session

        .. code:: pycon

            >>> from ansys.mechanical.core import launch_mechanical
            >>> mechanical = launch_mechanical()
            >>> mechanical
            Ansys Mechanical [Ansys Mechanical Enterprise]
            Product Version:{mechanical_version}
            Software build date: {build_date}

    .. tab-item:: Embedding

        .. code:: pycon

            >>> from ansys.mechanical.core import App
            >>> app = App()
            >>> print(app)
            Ansys Mechanical [Ansys Mechanical Enterprise]
            Product Version:{mechanical_version}
            Software build date: {build_date}

        .. note::

           On Linux, prepend ``mechanical-env`` before starting Python:

           .. code:: shell

              $ mechanical-env python

If you are not sure which mode to choose, see :ref:`ref_choose_your_mode`.
