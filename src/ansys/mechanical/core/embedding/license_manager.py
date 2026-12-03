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


"""License Manager."""

from typing import Any

from ansys.mechanical.core import LOG
from ansys.mechanical.core._capabilities import Capabilities
from ansys.mechanical.core.errors import VersionError


class _LicenseAdapter:
    """Provides license operations shared by every Mechanical licensing object.

    Subclasses name the ``ExtAPI.Application`` object to use and implement the
    operations whose .NET calls differ between versions.
    """

    _api_name = ""

    def __init__(self, app):
        self._app = app
        self._api = None

    @property
    def status_enum(self) -> Any:  # Ansys.Mechanical.DataModel.Enums.LicenseStatus
        import Ansys

        return Ansys.Mechanical.DataModel.Enums.LicenseStatus

    @property
    def _target(self):
        if self._api is None:
            self._api = getattr(self._app.ExtAPI.Application, self._api_name)
        return self._api

    def get_all_licenses(self) -> list[str]:
        return self._target.GetAllLicenses()

    def get_license_status(self, license_name: str) -> Any:
        return self._target.GetLicenseStatus(license_name)

    def set_license_status(self, license_name: str, enabled: bool) -> None:
        status = self.status_enum.Enabled if enabled else self.status_enum.Disabled
        self._target.SetLicenseStatus(license_name, status)

    def save(self) -> None:
        self._target.Save()

    def move_to_index(self, license_name: str, location: int) -> None:
        self._target.MoveLicenseToLocation(license_name, location)

    def reset(self) -> None:
        self._target.Reset()

    def activate(self, license: str | list[str] | None) -> None:
        raise NotImplementedError

    def deactivate(self) -> None:
        raise NotImplementedError

    def get_current_licenses(self) -> list[str]:
        raise NotImplementedError


class _PreferenceAdapter(_LicenseAdapter):
    """Provides license operations through ``LicensePreference`` (Mechanical 252 to 261)."""

    _api_name = "LicensePreference"

    def activate(self, license: str | list[str] | None) -> None:
        from System import String
        from System.Collections.Generic import List as DotNetList

        if license is None:
            self._target.ActivateLicense()
        elif isinstance(license, str):
            self._target.ActivateLicense(String(license))
        else:
            licenses = DotNetList[String]()
            for lic in license:
                licenses.Add(String(lic))
            self._target.ActivateLicense(licenses)

    def deactivate(self) -> None:
        self._target.DeActivateLicense()

    def get_current_licenses(self) -> list[str]:
        raise VersionError("Getting the current licenses requires Mechanical 2027 R1 or later.")


class _CoordinatorAdapter(_LicenseAdapter):
    """Provides license operations through ``LicenseCoordinator`` (Mechanical 271+)."""

    _api_name = "LicenseCoordinator"

    def activate(self, license: str | list[str] | None) -> None:
        from System import Array, String

        if license is None:
            self._target.ActivateLicenses()
        elif isinstance(license, str):
            self._target.ActivateLicenses(Array[String]([license]))
        else:
            self._target.ActivateLicenses(Array[String](license))

    def deactivate(self) -> None:
        self._target.DeactivateLicenses()

    def get_current_licenses(self) -> list[str]:
        return list(self._target.CurrentLicenses)


class LicenseManager:
    """Class to manage licenses in Ansys Mechanical.

    This class provides methods to enable, disable, and check the status of licenses.
    It also allows for moving licenses to specific indices in the license preference list.
    It is initialized with an instance of the Ansys Mechanical application.
    """

    def __init__(self, app, *, adapter: _LicenseAdapter | None = None):
        """Initialize the license manager.

        Parameters
        ----------
        app : ansys.mechanical.core.embedding.App
            Mechanical application whose licenses are managed.
        adapter : _LicenseAdapter, default: None
            Licensing object to use. ``None`` selects the one that matches the
            version of ``app``.
        """
        if adapter is None:
            if Capabilities(app.version).license_coordinator:
                adapter = _CoordinatorAdapter(app)
            else:
                adapter = _PreferenceAdapter(app)
        self._adapter = adapter

    @property
    def _license_status(self) -> Any:  # Ansys.Mechanical.DataModel.Enums.LicenseStatus
        return self._adapter.status_enum

    def get_all_licenses(self) -> list[str]:
        """Return list of all licenses."""
        return self._adapter.get_all_licenses()

    def get_license_status(
        self, license_name: str
    ) -> Any:  # Returns Ansys.Mechanical.DataModel.Enums.LicenseStatus
        """Return status of the specific license.

        Parameters
        ----------
        license_name : str
            Name of the license to check.

        Returns
        -------
        "Ansys.Mechanical.DataModel.Enums.LicenseStatus"
            The status of the license.
        """
        status = self._adapter.get_license_status(license_name)
        LOG.info(f"{license_name} status: {status}")
        return status

    def set_license_status(self, license_name: str, status: bool) -> None:
        """Set the status of a license and save the preference.

        Parameters
        ----------
        license_name : str
            Name of the license to set the status for.
        status : bool
            True to enable the license, False to disable it.
        """
        self._adapter.set_license_status(license_name, status)
        LOG.info(f"{license_name} is {'enabled' if status else 'disabled'}.")
        self._adapter.save()

    def show(self) -> None:
        """Print all licenses and their status."""
        for lic in self.get_all_licenses():
            print(f"{lic} - {self._adapter.get_license_status(lic)}")

    def get_current_licenses(self) -> list[str]:
        """Return the currently active (checked-out) licenses.

        Requires Mechanical 271 or later.

        Returns
        -------
        list[str]
            Names of the currently active licenses.

        Raises
        ------
        VersionError
            If the Mechanical version is earlier than 271.
        """
        return self._adapter.get_current_licenses()

    def disable_session_license(self) -> None:
        """Disable active license for current session."""
        self._adapter.deactivate()

    def enable_session_license(self, license: str | list[str] | None = None) -> None:
        """Enable license(s) for the current session.

        Parameters
        ----------
        license : Optional[Union[str, List[str]]], optional
            If None, activates the first enabled license in the priority order.
            If a string, activates that specific license.
            If a list of strings, activates all specified licenses in the order provided.
        """
        if not (license is None or isinstance(license, (str, list))):
            raise TypeError("License must be None, a string, or a list of strings.")
        self._adapter.activate(license)
        LOG.info(f"License(s) {license} enabled for the current session.")

    def move_to_index(self, license_name: str, location: int) -> None:
        """Move a license preference.

        Move license to zero-based index location in the license preference list.
        This is useful for setting the preferred license location.

        Parameters
        ----------
        license_name : str
            License name.
        location : int
            Location to move the license to.

        Examples
        --------
        Move Ansys Mechanical Premium to the first location.

        >>> license_manager = LicenseManager(app)
        >>> license_manager.move_to_index("Ansys Mechanical Premium", 0)
        """
        LOG.info(f"Moving license preference for {license_name} to location {location}")
        self._adapter.move_to_index(license_name, location)
        self._adapter.save()

    def reset_preference(self) -> None:
        """Reset the license preference.

        This method will reset the license location order and the status of all licenses
        to the default state.
        """
        LOG.info("Resetting license preferences to default state.")
        self._adapter.reset()
