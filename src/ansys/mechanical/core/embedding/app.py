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

"""Main application class for embedded Mechanical."""

from __future__ import annotations

import atexit
import os
from pathlib import Path
import typing

from ansys.mechanical.core import LOG
from ansys.mechanical.core._capabilities import Capabilities
from ansys.mechanical.core.embedding import initializer, runtime
from ansys.mechanical.core.embedding.addins import AddinConfiguration
from ansys.mechanical.core.embedding.appdata import UniqueUserProfile
from ansys.mechanical.core.embedding.imports import global_entry_points, global_variables
from ansys.mechanical.core.embedding.license_manager import LicenseManager
from ansys.mechanical.core.embedding.mechanical_warnings import (
    connect_warnings,
    disconnect_warnings,
)
from ansys.mechanical.core.embedding.poster import Poster
import ansys.mechanical.core.embedding.shell as shell
from ansys.mechanical.core.embedding.ui import launch_ui
from ansys.mechanical.core.embedding.utils import GetterWrapper
from ansys.mechanical.core.feature_flags import get_command_line_arguments

if typing.TYPE_CHECKING:
    # Make sure to run ``ansys-mechanical-ideconfig`` to add the autocomplete settings to VS Code
    # Run ``ansys-mechanical-ideconfig --help`` for more information
    import Ansys  # pragma: no cover

try:
    import ansys.tools.visualization_interface  # noqa: F401

    HAS_ANSYS_GRAPHICS = True
    """Whether or not ansys-tools-visualization-interface is available."""
except ImportError:
    HAS_ANSYS_GRAPHICS = False

# TODO: Re-enable when pywin bug is fixed
# shell.initialize_ipython_shell()


def _get_default_addin_configuration() -> AddinConfiguration:
    configuration = AddinConfiguration()
    return configuration


_INSTANCES: list[App] = []
"""List of instances."""

_INITIALIZED: bool = False
"""Whether the embedded application has been initialized."""


def _atexit_embedded_app(instances):  # pragma: nocover
    if len(instances) > 0:
        instance = instances[0]
        if instance._started_interactive_shell:
            shell.end_interactive_shell()
        else:
            instance._dispose()


def _cleanup_private_appdata(profile: UniqueUserProfile):
    profile.cleanup()


def _set_temporary_directory(temp: str | Path) -> None:
    temp_path = str(temp)
    os.environ["TEMP"] = temp_path
    os.environ["TMP"] = temp_path
    os.environ["TMPDIR"] = temp_path


def _start_application(
    configuration: AddinConfiguration, version, db_file, _additional_args
) -> App:
    import clr

    clr.AddReference("Ansys.Mechanical.Embedding")
    import Ansys

    if configuration.no_act_addins:
        os.environ["ANSYS_MECHANICAL_STANDALONE_NO_ACT_EXTENSIONS"] = "1"

    addin_configuration_name = configuration.addin_configuration
    if not Capabilities(version).startup_arguments:
        return Ansys.Mechanical.Embedding.Application(db_file, addin_configuration_name)
    return Ansys.Mechanical.Embedding.Application(
        db_file, addin_configuration_name, _additional_args
    )


def _additional_args(readonly: bool, feature_flags: list, start_license: str, version: int) -> str:
    """Generate additional command line arguments for the application."""
    additional_args = ""
    if not Capabilities(version).startup_arguments:
        if readonly or feature_flags or start_license:
            LOG.warning(
                "The readonly, feature_flags and start_license arguments are only supported "
                "with version 2026R1 and later."
            )
        return additional_args
    if readonly:
        additional_args += " -readonly"
    if feature_flags:
        flag_args = get_command_line_arguments(feature_flags)
        additional_args += " " + " ".join(flag_args)
    if start_license:
        if readonly:
            LOG.warning("The start_license argument is ignored when readonly is set to True.")
        additional_args += f" -p {start_license}"
    return additional_args


def _normalize_file_path(path: str | Path) -> str:
    """Return an absolute filesystem path as a string.

    Mechanical save APIs can reject filename-only inputs on some platforms.
    Normalizing to an absolute path ensures consistent behavior.
    """
    return str(Path(path).resolve())


def is_initialized() -> bool:
    """Check if the app has been initialized."""
    return _INITIALIZED


class App:
    """Mechanical embedding Application.

    Parameters
    ----------
    db_file : str, optional
        Path to a mechanical database file (.mechdat or .mechdb).
    version : int, optional
        Version number of the Mechanical application.
    private_appdata : bool, optional
        Setting for a temporary AppData directory. Default is False.
        Enables running parallel instances of Mechanical.
    temp : str or pathlib.Path, optional
        Directory to use for temporary solve files. When ``private_appdata`` is
        ``True``, this directory takes precedence over the private profile's
        temporary directory. The default is ``None``.
    globals : dict, optional
        Global variables to be updated. For example, globals().
        Replaces "app.update_globals(globals())".
    config : AddinConfiguration, optional
        Configuration for addins. By default "Mechanical" is used and ACT Addins are disabled.
    copy_profile : bool, optional
        Whether to copy the user profile when private_appdata is True. Default is True.
    enable_logging : bool, optional
        Whether to enable logging. Default is True.
    log_level : str, optional
        The logging level for the application. Default is "WARNING".
    pep8 : bool, optional
        Whether to enable PEP 8 style binding for the assembly. Default is False.
    readonly : bool, optional
        Whether to open the application in read-only mode. Default is False.
    feature_flags : list, optional
        List of feature flag names to enable. Default is [].
        Available flags include: 'ThermalShells', 'MultistageHarmonic', 'CPython'.
    remove_lock : bool, optional
        Whether to remove the lock file if it exists before opening the project file
        specified by ``db_file``. Default is False.
    reuse_instance : bool, optional
        When ``True``, gallery instance sharing is skipped for this constructor,
        so initialization follows the same path as when the module-level
        ``BUILDING_GALLERY`` flag is ``False``. Use this to opt out of gallery
        sharing without assigning ``pymechanical.BUILDING_GALLERY = False`` (for
        example when the flag is set globally for documentation builds).
        Default is ``False``.

    Examples
    --------
    Create App with Mechanical project file and version:

    >>> from ansys.mechanical.core import App
    >>> app = App(db_file="path/to/file.mechdat", version=261)

    Disable copying the user profile when private appdata is enabled

    >>> app = App(private_appdata=True, copy_profile=False)

    Set a custom directory for temporary solve files

    >>> app = App(temp="path/to/temp")

    Update the global variables with globals

    >>> app = App(globals=globals())

    Create App with "Mechanical" configuration and no ACT Addins

    >>> from ansys.mechanical.core.embedding import AddinConfiguration
    >>> from ansys.mechanical.core import App
    >>> config = AddinConfiguration("Mechanical", no_act_addins=True)
    >>> app = App(config=config)

    Set log level

    >>> app = App(log_level="INFO")

    ... INFO -  -  app - log_info - Starting Mechanical Application

    Create App in read-only mode

    >>> app = App(readonly=True)

    Create App with feature flags enabled

    >>> app = App(feature_flags=["CPython", "ThermalShells"])

    """

    def __init__(
        self,
        db_file: str | None = None,
        private_appdata: bool = False,
        *,
        temp: str | Path | None = None,
        reuse_instance: bool = False,
        **kwargs: typing.Any,
    ) -> None:
        """Construct an instance of the mechanical Application."""
        global _INSTANCES, _INITIALIZED
        from ansys.mechanical.core import BUILDING_GALLERY

        use_gallery_sharing = BUILDING_GALLERY and not reuse_instance

        remove_lock = kwargs.get("remove_lock", False)

        self._enable_logging = kwargs.get("enable_logging", True)
        if self._enable_logging:
            self._log = LOG
            self._log_level = kwargs.get("log_level", "WARNING")
            self._log.setLevel(self._log_level)

        self.log_info("Starting Mechanical Application")

        # Get the globals dictionary from kwargs
        user_globals = kwargs.get("globals")

        # Get the interactive mode from kwargs
        self._interactive_mode = kwargs.get("interactive", False)

        # Set messages to None before BUILDING_GALLERY check
        self._messages = None

        version = kwargs.get("version")
        if version is not None:
            try:
                version = int(version)
            except ValueError:
                raise ValueError(
                    "The version must be an integer or of type that can be converted to an integer."
                )

        # If the building gallery flag is set, we need to share the instance
        # This can apply to running the `make -C doc html` command
        if use_gallery_sharing:
            if _INITIALIZED:
                # Get the first instance of the app
                instance: App = _INSTANCES[0]
                # Point to the same underlying application object
                instance._share(self)
                # Update the globals if provided in kwargs
                if user_globals:
                    # The next line is covered by test_globals_kwarg_building_gallery
                    instance.update_globals(user_globals)  # pragma: nocover
                # Open the mechdb file if provided
                if db_file is not None:
                    self.open(db_file, remove_lock=remove_lock)
                return
        if _INITIALIZED:
            raise RuntimeError("Cannot have more than one embedded mechanical instance!")

        self._version = initializer.initialize(version)

        if not Capabilities(self._version).interactive and self.interactive:
            raise RuntimeError("Interactive mode is only supported starting with version 261")

        configuration = kwargs.get("config", _get_default_addin_configuration())

        if private_appdata:
            copy_profile = kwargs.get("copy_profile", True)
            new_profile_name = f"PyMechanical-{os.getpid()}"
            profile = UniqueUserProfile(new_profile_name, copy_profile=copy_profile)
            profile.update_environment(os.environ)
        if temp is not None:
            _set_temporary_directory(temp)

        pep8_alias = kwargs.get("pep8", False)
        readonly = kwargs.get("readonly", False)
        start_license = kwargs.get("start_license", "")
        feature_flags = kwargs.get("feature_flags", [])
        additional_args = _additional_args(readonly, feature_flags, start_license, self._version)
        self._prepare_interactive_mode()
        runtime.initialize(self._version, pep8_aliases=pep8_alias)

        if remove_lock and db_file is not None:
            self._remove_lock_file(db_file)

        self._app = _start_application(configuration, self._version, db_file, additional_args)

        self._disposed = False
        _INSTANCES.append(self)
        # Must register before _atexit_embedded_app so cleanup runs after Dispose (atexit is LIFO).
        if private_appdata:
            atexit.register(_cleanup_private_appdata, profile)
        if not _INITIALIZED:
            atexit.register(_atexit_embedded_app, _INSTANCES)
            _INITIALIZED = True

        self._handle_interactive_shell()

        connect_warnings(self)
        self._poster = None

        self._updated_scopes: list[dict[str, typing.Any]] = []
        self._subscribe()
        if user_globals:
            self.update_globals(user_globals)

        # Licensing API is available only for version 2025R2 and later
        self._license_manager = None
        if Capabilities(self.version).license_manager:
            self._license_manager = LicenseManager(self)

        # Initialize helpers
        self._helpers = None

    def __repr__(self):
        """Get the product info."""
        import clr

        clr.AddReference("Ansys.Mechanical.Application")
        import Ansys

        return Ansys.Mechanical.Application.ProductInfo.ProductInfoAsString

    def __enter__(self):  # pragma: no cover
        """Enter the scope."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):  # pragma: no cover
        """Exit the scope."""
        self._dispose()

    def _dispose(self):
        if self._disposed:
            return
        self._unsubscribe()
        disconnect_warnings(self)
        self._app.Dispose()
        self._disposed = True

    def _prepare_interactive_mode(self):
        if not self.interactive:
            return
        if not Capabilities(self._version).interactive:
            raise RuntimeError("Interactive mode is only supported starting with version 261")
        if os.name != "nt":
            if os.environ.get("ANSYS_MECHANICAL_EMBEDDING_LINUX_UI", False) is False:
                raise RuntimeError("Interactive mode is only supported on windows")
        os.environ["ANSYS_MECHANICAL_EMBEDDING_START_WITH_UI"] = "1"

    def _handle_interactive_shell(self):
        self._started_interactive_shell = False
        if not self.interactive:
            return
        shell.start_interactive_shell(self)
        self._started_interactive_shell = True

    def _remove_lock_file(self, db_file):
        """Remove the lock file for the given project file if it exists."""
        file_path = Path(db_file)
        lock_file = file_path.parent / f"{file_path.stem}_Mech_Files" / ".mech_lock"
        if lock_file.exists():
            self.log_warning(
                f"Removing the lock file, {lock_file}, before opening the project. "
                "This may corrupt the project file."
            )
            lock_file.unlink()

    def wait_with_dialog(self):
        """Block python while an interactive pop-up is displayed.

        While that pop-up is displayed, Mechanical's main thread will
        not be blocked.
        """
        if not self.interactive:
            raise RuntimeError("wait_with_dialog is only supported in interactive mode!")
        if not Capabilities(self.version).interactive:
            raise RuntimeError("wait_with_dialog is only supported with Mechanical 261")
        # Wait with dialog open
        self._app.BlockingModalDialog("Wait with dialog", "PyMechanical")

    @property
    def interactive(self) -> bool:
        """Get whether the application is running in interactive mode."""
        return self._interactive_mode

    def open(self, db_file, remove_lock=False):
        """Open the db file.

        Parameters
        ----------
        db_file : str
            Path to a Mechanical database file (.mechdat or .mechdb).
        remove_lock : bool, optional
            Whether or not to remove the lock file if it exists before opening the project file.
        """
        self.log_info(f"Opening {db_file} ...")
        if remove_lock:
            self._remove_lock_file(db_file)
        self.DataModel.Project.Open(db_file)

    def save(self, path=None):
        """Save the project."""
        if path is not None:
            self.DataModel.Project.Save(_normalize_file_path(path))
        else:
            self.DataModel.Project.Save()

    def save_as(self, path: str, overwrite: bool = False, remove_lock: bool = False):
        """
        Save the project as a new file.

        If the `overwrite` flag is enabled, the current saved file is replaced with the new file.

        Parameters
        ----------
        path : str
            The path where the file needs to be saved.
        overwrite : bool, optional
            Whether the file should be overwritten if it already exists (default is False).
        remove_lock : bool, optional
            Whether to remove the lock file if it exists before saving the project file.

        Raises
        ------
        Exception
            If the file already exists at the specified path and `overwrite` is False.
        """
        normalized_path = _normalize_file_path(path)
        if not Path(normalized_path).exists():
            self.DataModel.Project.SaveAs(normalized_path)
            return

        if not overwrite:
            raise FileExistsError(
                f"File already exists in {path}, Use ``overwrite`` flag to "
                "replace the existing file."
            )

        if remove_lock:
            file_path = Path(normalized_path)
            associated_dir = file_path.parent / f"{file_path.stem}_Mech_Files"
            lock_file = associated_dir / ".mech_lock"
            # Remove the lock file if it exists before saving the project file
            if lock_file.exists():
                self.log_warning(f"Removing the lock file, {lock_file}... ")
                lock_file.unlink()
        try:
            self.DataModel.Project.SaveAs(normalized_path, overwrite)
        except Exception as e:
            error_msg = str(e)
            if "The project is locked by" in error_msg:
                self.log_error(
                    f"Failed to save project as {path}: {error_msg}\n"
                    "Hint: The project file is locked. "
                    "Try using the 'remove_lock=True' option when saving the project."
                )
            else:
                self.log_error(f"Failed to save project as {path}: {error_msg}")
            raise e

    def launch_gui(
        self, delete_tmp_on_close: bool = True, dry_run: bool = False, readonly: bool = False
    ):
        """Launch the GUI.

        Parameters
        ----------
        delete_tmp_on_close : bool, optional
            Whether to delete the temporary project copy once the GUI exits.
            Default is ``True``.
        dry_run : bool, optional
            Whether to print the launch command instead of launching the GUI.
            Default is ``False``.
        readonly : bool, optional
            Whether to launch the GUI in read-only mode. Default is ``False``.
        """
        launch_ui(self, delete_tmp_on_close, dry_run, readonly)

    def new(self):
        """Clear to a new application."""
        self.DataModel.Project.New()

    def close(self):
        """Close the active project."""
        # Call New() to remove the lock file of the
        # current project on close.
        self.DataModel.Project.New()

    def exit(self):
        """Exit the application."""
        self._unsubscribe()
        self.ExtAPI.Application.Exit()

    def execute_script(self, script: str) -> typing.Any:
        """Execute the given script with the internal IronPython engine."""
        script_scope = "pymechanical-internal"
        if not hasattr(self, "script_engine"):
            import clr

            clr.AddReference("Ansys.Mechanical.Scripting")
            import Ansys

            # CreateEngine API without parameters creates an IronPython engine
            script_engine = Ansys.Mechanical.Scripting.EngineFactory.CreateEngine()
            empty_scope = False
            debug_mode = False
            script_engine.CreateScope(script_scope, empty_scope, debug_mode)
            self.script_engine = script_engine
        light_mode = True
        args = None
        rets = None
        script_result = self.script_engine.ExecuteCode(script, script_scope, light_mode, args, rets)
        error_msg = "Failed to execute the script"
        if script_result is None:
            raise RuntimeError(error_msg)
        if script_result.Error is not None:
            error_msg += f": {script_result.Error.Message}"
            raise RuntimeError(error_msg)
        return script_result.Value

    def execute_script_from_file(self, file_path=None):
        """Execute the given script from file with the internal IronPython engine."""
        file_path = Path(file_path)
        if not file_path.is_file():
            raise FileNotFoundError(f"The file {file_path} does not exist.")
        data = file_path.read_text(encoding="utf-8")
        try:
            return self.execute_script(data)
        except RuntimeError as e:
            raise RuntimeError(f"Error in '{file_path}': {e}") from e

    def plotter(self, obj=None) -> typing.Any | None:
        """Return ``ansys.tools.visualization_interface.Plotter`` object."""
        if not HAS_ANSYS_GRAPHICS:
            LOG.warning(
                "Use ``pip install ansys-mechanical-core[graphics]`` to enable this option."
            )
            return None

        if not Capabilities(self.version).plotting:
            LOG.warning("Plotting is only supported with version 2024R2 and later!")
            return None

        if self.Model.Geometry.Children.Count == 0:
            LOG.warning("No geometry is loaded. Open a model before plotting.")
            return None

        from ansys.mechanical.core.embedding.graphics.embedding_plotter import to_plotter

        return to_plotter(self, obj)

    def plot(self, obj=None) -> None:
        """Visualize the model in 3d.

        Requires installation using the graphics option. E.g.
        pip install ansys-mechanical-core[graphics]

        Examples
        --------
        >>> from ansys.mechanical.core import App
        >>> app = App()
        >>> app.open("path/to/file.mechdat")
        >>> app.plot()
        """
        if self.interactive:
            raise RuntimeError("Plotting is not allowed in interactive mode")

        import sys

        if sys.platform != "win32" and not any(
            os.environ.get(var) for var in ("DISPLAY", "WAYLAND_DISPLAY")
        ):
            raise RuntimeError(
                "No display is available. Use 'xvfb-run' to run the application "
                "on a system without a display."
            )

        _plotter = self.plotter(obj)

        if _plotter is None:
            print("nothing to plot!")
            return

        return _plotter.show()

    @property
    def poster(self) -> Poster:
        """Returns an instance of Poster."""
        if self._poster is None:
            self._poster = Poster()
        return self._poster

    @property
    def DataModel(self) -> Ansys.Mechanical.DataModel.Interfaces.DataModelObject:  # noqa: N802
        """Return the DataModel."""
        return GetterWrapper(self._app, lambda app: app.DataModel)

    @property
    def ExtAPI(self) -> Ansys.ACT.Interfaces.Mechanical.IMechanicalExtAPI:  # noqa: N802
        """Return the ExtAPI object."""
        return GetterWrapper(self._app, lambda app: app.ExtAPI)

    @property
    def Tree(self) -> Ansys.ACT.Automation.Mechanical.Tree:  # noqa: N802
        """Return the Tree object."""
        return GetterWrapper(self._app, lambda app: app.DataModel.Tree)

    @property
    def Model(self) -> Ansys.ACT.Automation.Mechanical.Model:  # noqa: N802
        """Return the Model object."""
        return GetterWrapper(self._app, lambda app: app.DataModel.Project.Model)

    @property
    def Graphics(self) -> Ansys.ACT.Common.Graphics.MechanicalGraphicsWrapper:  # noqa: N802
        """Return the Graphics object."""
        return GetterWrapper(self._app, lambda app: app.ExtAPI.Graphics)

    @property
    def readonly(self):
        """Return whether the Mechanical object is read-only."""
        import Ansys

        return Ansys.ACT.Mechanical.MechanicalAPI.Instance.ReadOnlyMode

    @property
    def version(self):
        """Returns the version of the app."""
        return self._version

    @property
    def project_directory(self):
        """Returns the current project directory."""
        return self.DataModel.Project.ProjectDirectory

    @property
    def messages(self):
        """Lazy-load the MessageManager."""
        if self._messages is None:
            from ansys.mechanical.core.embedding.messages import MessageManager

            self._messages = MessageManager(self._app)
        return self._messages

    @property
    def license_manager(self):
        """Return license manager."""
        if self._license_manager is None:
            raise RuntimeError("LicenseManager is only available for version 252 and later.")
        return self._license_manager

    @property
    def helpers(self):
        """Return the Helpers instance."""
        if self._helpers is None:
            from ansys.mechanical.core.embedding.helpers import Helpers

            self._helpers = Helpers(self)
        return self._helpers

    def _share(self, other) -> None:
        """Shares the state of self with other.

        Other is another instance of App.
        This is used when the BUILDING_GALLERY flag is on and the constructor
        was not called with ``reuse_instance=True``.
        In that mode, multiple instance of App are used, but
        they all point to the same underlying application
        object. Because of that, special care needs to be
        taken to properly share the state. Other will be
        a "weak reference", which doesn't own anything.
        """
        # the other app is not expecting to have a project
        # already loaded
        self.new()

        # set up the type hint (typing.Self is python3.11+)

        # copy `self` state to other.
        other._app = self._app
        other._version = self._version
        other._poster = self._poster
        other._updated_scopes = self._updated_scopes
        other._helpers = self._helpers

        # Share logging configuration
        other._enable_logging = self._enable_logging
        other._log = self._log
        other._log_level = self._log_level

        # Share interactive mode and shell state
        other._interactive_mode = self._interactive_mode
        other._started_interactive_shell = self._started_interactive_shell

        # Share lazy-loaded instances
        other._messages = self._messages
        other._license_manager = self._license_manager

        # all events will be handled by the original App instance
        other._subscribed = False

        # finally, set the other disposed flag to be true
        # so that the shutdown sequence isn't duplicated
        other._disposed = True

    def _subscribe(self):
        try:
            # This will throw an error when using pythonnet because
            # EventSource isn't defined on the IApplication interface
            self.ExtAPI.Application.EventSource.OnWorkbenchReady += self._on_workbench_ready
            self._subscribed = True
        except Exception:
            self._subscribed = False

    def _unsubscribe(self):
        if not self._subscribed:
            return
        self._subscribed = False
        self.ExtAPI.Application.EventSource.OnWorkbenchReady -= self._on_workbench_ready

    def _on_workbench_ready(self, sender, args) -> None:
        self._update_all_globals()

    def update_globals(self, globals_dict: dict[str, typing.Any], enums: bool = True) -> None:
        """Update global variables.

        When scripting inside Mechanical, the Mechanical UI automatically
        sets global variables in Python. PyMechanical cannot do that automatically,
        but this method can be used.

        By default, all enums will be imported too. To avoid including enums, set
        the `enums` argument to False.

        Examples
        --------
        >>> from ansys.mechanical.core import App
        >>> app = App()
        >>> app.update_globals(globals())
        """
        self._updated_scopes.append(globals_dict)
        globals_dict.update(global_variables(self, enums))

    def _update_all_globals(self) -> None:
        for scope in self._updated_scopes:
            scope.update(global_entry_points(self))

    def _print_tree(self, node, max_lines, lines_count, indentation):
        """Recursively print till provided maximum lines limit.

        Each object in the tree is expected to have the following attributes:
         - Name: The name of the object.
         - Suppressed : Print as suppressed, if object is suppressed.
         - Children: Checks if object have children.
           Each child node is expected to have the all these attributes.

        Parameters
        ----------
        lines_count: int, optional
            The current count of lines printed. Default is 0.
        indentation: str, optional
            The indentation string used for printing the tree structure. Default is "".
        """
        if lines_count >= max_lines and max_lines != -1:
            print(f"... truncating after {max_lines} lines")
            return lines_count

        if not hasattr(node, "Name"):
            raise AttributeError("Object must have a 'Name' attribute")

        state_icons = {
            "UnderDefined": " (?)",
            "Solved": " (✓)",
            "FullyDefined": " (✓)",
            "NotSolved": " (⚡︎)",
            "Obsolete": " (⚡︎)",
            "SolveFailed": " (✕)",
        }

        node_name = node.Name
        if hasattr(node, "Suppressed") and node.Suppressed is True:
            node_name += " (Suppressed)"
        if hasattr(node, "ObjectState"):
            node_name += state_icons.get(str(node.ObjectState), "")
        print(f"{indentation}├── {node_name}")
        lines_count += 1

        if lines_count >= max_lines and max_lines != -1:
            print(f"... truncating after {max_lines} lines")
            return lines_count

        if hasattr(node, "Children") and node.Children is not None and node.Children.Count > 0:
            for child in node.Children:
                lines_count = self._print_tree(child, max_lines, lines_count, indentation + "|  ")
                if lines_count >= max_lines and max_lines != -1:
                    break

        return lines_count

    def print_tree(self, node=None, max_lines=80, lines_count=0, indentation=""):
        """
        Print the hierarchical tree representation of the Mechanical project structure.

        Parameters
        ----------
        node: DataModel object, optional
            The starting object of the tree.
        max_lines: int, optional
            The maximum number of lines to print. Default is 80. If set to -1, no limit is applied.

        Raises
        ------
        AttributeError
            If the node does not have the required attributes.

        Examples
        --------
        >>> from ansys.mechanical.core import App
        >>> app = App(globals=globals())
        >>> app.print_tree()
        ... ├── Project
        ... |  ├── Model
        ... |  |  ├── Geometry Imports (⚡︎)
        ... |  |  ├── Geometry (?)
        ... |  |  ├── Materials (✓)
        ... |  |  ├── Coordinate Systems (✓)
        ... |  |  |  ├── Global Coordinate System (✓)
        ... |  |  ├── Remote Points (✓)
        ... |  |  ├── Mesh (?)

        >>> app.print_tree(Model, 3)
        ... ├── Model
        ... |  ├── Geometry Imports (⚡︎)
        ... |  ├── Geometry (?)
        ... ... truncating after 3 lines

        >>> app.print_tree(max_lines=2)
        ... ├── Project
        ... |  ├── Model
        ... ... truncating after 2 lines
        """
        if node is None:
            node = self.DataModel.Project
        self._print_tree(node, max_lines, lines_count, indentation)

    def log_debug(self, message):
        """Log the debug message."""
        if not self._enable_logging:
            return
        self._log.debug(message)

    def log_info(self, message):
        """Log the info message."""
        if not self._enable_logging:
            return
        self._log.info(message)

    def log_warning(self, message):
        """Log the warning message."""
        if not self._enable_logging:
            return
        self._log.warning(message)

    def log_error(self, message):
        """Log the error message."""
        if not self._enable_logging:
            return
        self._log.error(message)
