.. _ref_version_support:

Version support
===============

The following table shows official Python support for Ansys Mechanical 2025 R1 and later.

Python compatibility
--------------------

Find your Mechanical release and Python version to see which PyMechanical
versions you can use. Version ranges refer to ``ansys-mechanical-core`` releases
on PyPI. **Dev only** means you need the 0.13.x development build.

.. |yes| replace:: :octicon:`check-circle-fill;1.2em;sd-text-success`
.. |no| replace:: :octicon:`x-circle-fill;1.2em;sd-text-danger`

.. csv-table::
   :header: Ansys Mechanical, Python 3.10 to 3.11, Python 3.12 to 3.13, Python 3.14, Development (0.13.x)
   :stub-columns: 1
   :class: sd-text-center

   2027 R1 (271), |no|,               Dev only,          Dev only,         |yes|
   2026 R1 (261), 0.12.4 to 0.12.12,  0.12.4 to 0.13.5,  0.12.8 to 0.13.5, |yes|
   2025 R2 (252), 0.11.27 to 0.12.12, 0.11.27 to 0.13.5, 0.12.8 to 0.13.5, |yes|
   2025 R1 (251), 0.11.12 to 0.12.12, 0.11.12 to 0.13.5, 0.12.8 to 0.13.5, |yes|

|no| Neither a released version nor the development build supports this combination.

|yes| The development build supports this Mechanical release with Python 3.12 through 3.14.

.. note::

   For Mechanical 2024 R2 and earlier or Python 3.9, expand
   **View historical version support** below.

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