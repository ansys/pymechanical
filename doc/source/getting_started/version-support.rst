.. _ref_version_support:

Version support
===============

The following table shows official Python support for Ansys Mechanical 2025 R2 and later.

Python compatibility
--------------------

Find your Ansys Mechanical release and read across the row to see which Python
versions the listed PyMechanical package supports.

.. |yes| replace:: :octicon:`check-circle-fill;1.2em;sd-text-success`
.. |no| replace:: :octicon:`x-circle-fill;1.2em;sd-text-danger`

.. csv-table::
   :header: Ansys Mechanical, Latest PyMechanical, 3.10, 3.11, 3.12, 3.13, 3.14
   :stub-columns: 1
   :class: sd-text-center

   2027 R1 (271), 0.13.x (dev), |no|,  |no|,  |yes|, |yes|, |yes|
   2026 R1 (261), 0.13.5,      |no|,  |no|,  |yes|, |yes|, |yes|
   2025 R2 (252), 0.13.5,      |no|,  |no|,  |yes|, |yes|, |yes|

|yes| Supported. |no| Not supported by the listed PyMechanical version.

.. note::

   For Mechanical 2025 R1 and earlier or older Python versions, expand
   **View historical version support** below. For example, you can use
   PyMechanical 0.12.12 with Mechanical 2025 R1 and Python 3.10 or 3.11.

For remote sessions, check the :ref:`gRPC transport requirements <grpc_security_version_requirements>`
for your operating system and Mechanical service pack.

.. dropdown:: View historical version support

   Find your Mechanical release in the column headings. For example, 23R2 means
   2023 R2. Choose a row with a check mark and use the Python and PyMechanical
   versions from that row.

   |yes| Officially supported by that PyMechanical release.
   |no| Not officially supported. The combination might still work.

   .. csv-table::
      :header: PyMechanical, Python, 23R2, 24R1, 24R2, 25R1, 25R2, 26R1, 27R1
      :stub-columns: 1
      :class: sd-text-center

      0.13.x (dev),        3.12 to 3.14, |no|,  |no|,  |no|,  |yes|, |yes|, |yes|, |yes|
      0.13.0 to 0.13.5,    3.12 to 3.14, |no|,  |no|,  |yes|, |yes|, |yes|, |yes|, |no|
      0.12.8 to 0.12.12,   3.10 to 3.14, |no|,  |no|,  |yes|, |yes|, |yes|, |yes|, |no|
      0.12.4 to 0.12.7,    3.10 to 3.13, |no|,  |no|,  |yes|, |yes|, |yes|, |yes|, |no|
      0.11.27 to 0.12.3,   3.10 to 3.13, |no|,  |yes|, |yes|, |yes|, |yes|, |no|,  |no|
      0.11.12 to 0.11.26,  3.10 to 3.13, |yes|, |yes|, |yes|, |yes|, |no|,  |no|,  |no|
      0.11.11,             3.10 to 3.13, |yes|, |yes|, |yes|, |no|,  |no|,  |no|,  |no|
      0.11.8 to 0.11.10,   3.10 to 3.12, |yes|, |yes|, |yes|, |no|,  |no|,  |no|,  |no|
      0.11.2 to 0.11.7,    3.9 to 3.12,  |yes|, |yes|, |yes|, |no|,  |no|,  |no|,  |no|
      0.11.0 to 0.11.1,    3.9 to 3.12,  |yes|, |yes|, |no|,  |no|,  |no|,  |no|,  |no|