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

"""Miscellaneous embedding tests."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time

import pytest

from ansys.mechanical.core.embedding.app import _normalize_file_path, is_initialized
from ansys.mechanical.core.embedding.cleanup_gui import cleanup_gui
from ansys.mechanical.core.embedding.initializer import SUPPORTED_MECHANICAL_EMBEDDING_VERSIONS
from ansys.mechanical.core.embedding.ui import _launch_ui
import ansys.mechanical.core.embedding.utils as utils


@pytest.mark.embedding
def test_app_repr(embedded_app):
    """Test repr of the Application class."""
    app_repr_lines = repr(embedded_app).splitlines()
    assert app_repr_lines[0].startswith("Ansys Mechanical")
    assert app_repr_lines[1].startswith("Product Version")
    assert app_repr_lines[2].startswith("Software build date:")


@pytest.mark.embedding
def test_deprecation_warning(embedded_app):
    """Test deprecation warnings."""
    harmonic_acoustic = embedded_app.Model.AddHarmonicAcousticAnalysis()
    with pytest.warns(UserWarning):
        harmonic_acoustic.SystemID
    with pytest.warns(UserWarning):
        harmonic_acoustic.AnalysisSettings.MultipleRPMs = True


@pytest.mark.embedding
def test_app_save_open(embedded_app, tmp_path: pytest.TempPathFactory):
    """Test save and open of the Application class."""
    import clr  # noqa: F401
    import System

    # save without a save_as throws an exception
    with pytest.raises(System.Exception):
        embedded_app.save()

    embedded_app.DataModel.Project.Name = "PROJECT 1"
    project_file = tmp_path / f"{NamedTemporaryFile().name}.mechdat"
    project_file_str = str(project_file)

    embedded_app.save_as(project_file_str)

    project_file_directory = str(project_file.with_suffix("")) + "_Mech_Files" + os.sep
    assert project_file_directory == embedded_app.project_directory

    with pytest.raises(Exception):
        embedded_app.save_as(project_file_str)
    embedded_app.save_as(project_file_str, overwrite=True)
    embedded_app.new()
    embedded_app.open(project_file_str)
    assert embedded_app.DataModel.Project.Name == "PROJECT 1"
    embedded_app.DataModel.Project.Name = "PROJECT 2"
    embedded_app.save()
    embedded_app.new()
    embedded_app.open(project_file_str)
    assert embedded_app.DataModel.Project.Name == "PROJECT 2"
    embedded_app.new()


def test_normalize_file_path_returns_absolute_path(tmp_path):
    """Test filename-only paths are normalized to absolute paths."""
    original_cwd = Path.cwd()
    try:
        os.chdir(tmp_path)
        normalized = _normalize_file_path("filename_only_test.mechdat")
    finally:
        os.chdir(original_cwd)

    assert Path(normalized).is_absolute()
    assert Path(normalized) == tmp_path / "filename_only_test.mechdat"


@pytest.mark.embedding
def test_app_update_globals_after_open(embedded_app, assets, graphics_test_mechdb_file):
    """Test save and open of the Application class."""
    embedded_app.update_globals(globals())
    # unless the global "Model" has been redirected to point to the new model from the project file
    # this will throw an exception
    embedded_app.new()
    embedded_app.open(str(graphics_test_mechdb_file))
    Model.AddNamedSelection()  # noqa


@pytest.mark.embedding
def test_explicit_interface(embedded_app):
    """Test save and open of the Application class."""
    embedded_app.update_globals(globals())
    try:
        namedselection = embedded_app.Model.AddNamedSelection()
        ids = list(namedselection.Ids)
        assert len(ids) == 0, f"Expected an empty Ids list, but got {ids}."
    except AttributeError as e:
        pytest.fail(
            f"{str(e)}. This might be related to pythonnet."
            "Uninstall pythonnet and install ansys-pythonnet."
        )


@pytest.mark.embedding
def test_app_version(embedded_app):
    """Test version of the Application class."""
    version = embedded_app.version
    assert type(version) is int
    assert version >= min(SUPPORTED_MECHANICAL_EMBEDDING_VERSIONS)


@pytest.mark.embedding
def test_nonblock_sleep(embedded_app):
    """Test non-blocking sleep."""
    t1 = time.time()
    utils.sleep(1000)
    t2 = time.time()
    assert (t2 - t1) >= 1


@pytest.mark.embedding
def test_app_print_tree(embedded_app, capsys, assets):
    """Test printing hierarchical tree of Mechanical ExtAPI object."""
    embedded_app.update_globals(globals())
    geometry_file = str(Path(assets) / "Eng157.x_t")
    geometry_import = embedded_app.Model.GeometryImportGroup.AddGeometryImport()
    geometry_import.Import(geometry_file)
    allbodies = embedded_app.Model.GetChildren(DataModelObjectCategory.Body, True)  # noqa: F821
    allbodies[0].Suppressed = True
    embedded_app.print_tree()
    captured = capsys.readouterr()
    printed_output = captured.out.strip()
    assert "Project" in printed_output
    assert "Suppressed" in printed_output

    embedded_app.print_tree(max_lines=2)
    captured = capsys.readouterr()
    printed_output = captured.out.strip()
    assert "Model" in printed_output
    assert "truncating after" in printed_output

    with pytest.raises(AttributeError):
        embedded_app.print_tree(embedded_app.DataModel)

    modal = embedded_app.Model.AddModalAnalysis()
    modal.Solution.Solve(True)
    embedded_app.print_tree()
    captured = capsys.readouterr()
    printed_output = captured.out.strip()
    assert all(symbol in printed_output for symbol in ["?", "⚡︎", "✕", "✓"])


@pytest.mark.embedding
def test_app_poster(embedded_app, printer):
    """The getters of app should be usable after a new().

    The C# objects referred to by ExtAPI, Model, DataModel, and Tree
    are reset on each call to app.new(), so storing them in
    global variables will be broken.

    To resolve this, we have to wrap those objects, and ensure
    that they properly redirect the calls to the appropriate C#
    object after a new()
    """
    version = embedded_app.version
    if os.name != "nt" and version < 242:
        """This test is effectively disabled for versions older than 242 on linux.

        This is because the function coded is distributed with the C# library
        Ansys.Mechanical.CPython.dll. That library only began to be shipping on
        linux in 2024 R2.
        """
        return
    poster = embedded_app.poster

    name = []
    error = []

    def change_name_async(poster):
        """Change_name_async will run a background thread.

        It will change the name of the project to "foo"
        """
        printer("change_name_async")

        def get_name():
            return embedded_app.DataModel.Project.Name

        def change_name():
            embedded_app.DataModel.Project.Name = "foo"

        def raise_ex():
            raise Exception("TestException")

        name.append(poster.post(get_name))
        printer("get_name")
        poster.post(change_name)
        printer("change_name")

        try:
            poster.try_post(raise_ex)
        except Exception as e:
            error.append(e)
        printer("raise_ex")

        name.append(poster.try_post(get_name))
        printer("get_name")

    import threading

    change_name_thread = threading.Thread(target=change_name_async, args=(poster,))
    change_name_thread.start()

    # The poster can't do anything unless the main thread is receiving
    # messages. The `sleep` utility puts Mechanical's main thread to
    # idle and only execute actions that have been posted to its main
    # thread, e.g. `change_name` that was posted by the poster.
    while True:
        utils.sleep(40)
        if not change_name_thread.is_alive():
            break
    change_name_thread.join()
    assert len(name) == 2
    assert name[0] == "Project"
    assert name[1] == "foo"
    assert embedded_app.DataModel.Project.Name == "foo"
    assert len(error) == 1
    assert str(error[0]) == "TestException"


@pytest.mark.embedding
def test_app_getters_notstale(embedded_app):
    """The getters of app should be usable after a new().

    The C# objects referred to by ExtAPI, Model, DataModel, and Tree
    are reset on each call to app.new(), so storing them in
    global variables will be broken.

    To resolve this, we have to wrap those objects, and ensure
    that they properly redirect the calls to the appropriate C#
    object after a new()
    """
    data_model = embedded_app.DataModel
    data_model.Project.Name = "a"
    model = embedded_app.Model
    model.Name = "b"
    embedded_app.new()
    assert data_model.Project.Name != "a"
    assert model.Name != "b"


@pytest.mark.embedding_scripts
@pytest.mark.python_env
def test_warning_message(test_env, pytestconfig, run_subprocess, rootdir):
    """Test Python.NET warning of the embedded instance using a test-scoped Python environment."""
    # set these to None to see output in the terminal
    stdout = subprocess.DEVNULL
    stderr = subprocess.DEVNULL

    # Install pymechanical
    subprocess.check_call(
        [test_env.python, "-m", "pip", "install", "-e", "."],
        cwd=rootdir,
        env=test_env.env,
        stdout=stdout,
        stderr=stderr,
    )

    # Install pythonnet
    subprocess.check_call(
        [test_env.python, "-m", "pip", "install", "pythonnet"],
        env=test_env.env,
        stdout=stdout,
        stderr=stderr,
    )

    # Initialize with pythonnet
    embedded_pythonnet_py = Path(rootdir) / "tests" / "scripts" / "pythonnet_warning.py"
    process, stdout, stderr = run_subprocess(
        [test_env.python, str(embedded_pythonnet_py), pytestconfig.getoption("ansys_version")]
    )

    # If UserWarning & pythonnet are in the stderr output, set warning to True.
    # Otherwise, set warning to False
    warning = True if "UserWarning" and "pythonnet" in stderr.decode() else False

    # # Assert warning message appears for embedded app
    assert warning, "UserWarning should appear in the output of the script"


@pytest.mark.embedding_scripts
def test_building_gallery(pytestconfig, run_subprocess, rootdir):
    """Test for building gallery check.

    When building the gallery, each example file creates another instance of the app.
    When the BUILDING_GALLERY flag is enabled, only one instance is kept (unless a
    constructor uses ``reuse_instance=True`` to opt out of sharing).
    This is to test the bug fixed in https://github.com/ansys/pymechanical/pull/784
    and will fail on PyMechanical version 0.11.0
    """
    version = pytestconfig.getoption("ansys_version")

    embedded_gallery_py = Path(rootdir) / "tests" / "scripts" / "build_gallery_test.py"

    process, stdout, stderr = run_subprocess(
        [sys.executable, str(embedded_gallery_py), version, "False"], None, False
    )
    stderr = stderr.decode()

    # Assert Exception
    assert "Cannot have more than one embedded mechanical instance" in stderr

    process, stdout, stderr = run_subprocess(
        [sys.executable, str(embedded_gallery_py), version, "True"]
    )
    stdout = stdout.decode()

    # Assert stdout after launching multiple instances
    assert "Multiple App launched with building gallery flag on" in stdout


@pytest.mark.embedding_scripts
def test_reuse_instance_bypasses_gallery_sharing(pytestconfig, run_subprocess, rootdir):
    """When BUILDING_GALLERY is True, ``reuse_instance=True`` skips the sharing path."""
    version = pytestconfig.getoption("ansys_version")
    script = Path(rootdir) / "tests" / "scripts" / "reuse_instance_test.py"
    _process, stdout, stderr = run_subprocess([sys.executable, str(script), version])
    stdout = stdout.decode()
    assert "reuse_instance bypassed gallery sharing as expected" in stdout


@pytest.mark.embedding
def test_shims_import_material(embedded_app, assets):
    """Test deprecation warning for shims import material."""
    from ansys.mechanical.core.embedding import shims

    embedded_app.update_globals(globals())
    material_file = str(Path(assets) / "eng200_material.xml")
    with pytest.warns(DeprecationWarning):
        shims.import_materials(embedded_app, material_file)


@pytest.mark.embedding
def test_rm_lockfile(embedded_app, tmp_path: pytest.TempPathFactory):
    """Test lock file is removed on close of embedded application."""
    mechdat_path = tmp_path / "test.mechdat"
    embedded_app.save(str(mechdat_path))
    embedded_app.close()

    lockfile_path = Path(embedded_app.project_directory) / ".mech_lock"
    # Assert lock file path does not exist
    assert not lockfile_path.exists()


@pytest.mark.embedding
def test_app_execute_script(embedded_app):
    """Test execute_script method."""
    embedded_app.update_globals(globals())
    result = embedded_app.execute_script("2+3")
    assert result == 5
    with pytest.raises(Exception):
        # This will throw an exception since no module named test available
        embedded_app.execute_script("import test")


class _RecordingLauncher:
    """Launcher that records the order in which ``_launch_ui`` calls it."""

    def __init__(self, process=""):
        self.ops = []
        self._process = process

    def save_original(self, app):
        self.ops.append("save_original")

    def save_temp_copy(self, app):
        self.ops.append("save_temp_copy")
        return "original.mechdb", "temp.mechdb"

    def open_original(self, app, mechdb_file):
        self.ops.append(("open_original", mechdb_file))

    def graphically_launch_temp(self, app, temp_file):
        self.ops.append(("graphically_launch_temp", temp_file))
        return self._process


class _FakeApp:
    """Stand-in for ``App`` with only what ``ui.py`` uses."""

    version = 261

    def __init__(self, saved=True):
        self._saved = saved

    def save(self):
        if not self._saved:
            raise Exception("project has no file name")


def test_launch_ui_requires_saved_app():
    """Test that ``_launch_ui`` refuses to run before the app has been saved."""
    launcher = _RecordingLauncher()

    with pytest.raises(RuntimeError, match="must have already been saved"):
        _launch_ui(_FakeApp(saved=False), False, launcher)
    assert launcher.ops == []


def test_launch_ui_call_order(capsys):
    """Test that ``_launch_ui`` saves, copies, reopens, then launches the temporary copy."""
    launcher = _RecordingLauncher(process="ansys-mechanical --project-file temp.mechdb")

    _launch_ui(_FakeApp(), False, launcher)

    assert launcher.ops == [
        "save_original",
        "save_temp_copy",
        ("open_original", "original.mechdb"),
        ("graphically_launch_temp", "temp.mechdb"),
    ]
    out = capsys.readouterr().out
    assert "ansys-mechanical --project-file temp.mechdb" in out
    assert "Opened a new mechanical session based on original.mechdb named temp.mechdb" in out


@pytest.mark.embedding
def test_launch_gui(embedded_app, tmp_path: pytest.TempPathFactory, capfd):
    """Test the GUI is launched for an embedded app."""
    mechdb_path = tmp_path / "test.mechdb"
    embedded_app.save(str(mechdb_path))
    embedded_app.launch_gui(delete_tmp_on_close=False, dry_run=True)
    embedded_app.close()
    out, err = capfd.readouterr()
    assert "ansys-mechanical --project-file" in out
    assert f"--graphical --revision {str(embedded_app.version)}" in out
    assert f"Opened a new mechanical session based on {mechdb_path}" in out


@pytest.mark.embedding
def test_launch_gui_with_underscores_in_filename(
    embedded_app, tmp_path: pytest.TempPathFactory, capfd
):
    """Test GUI launch works for mechdb filenames containing underscores."""
    mechdb_path = tmp_path / "test_with_underscores.mechdb"
    embedded_app.save(str(mechdb_path))
    embedded_app.launch_gui(delete_tmp_on_close=False, dry_run=True)
    embedded_app.close()
    out, err = capfd.readouterr()
    assert f"Opened a new mechanical session based on {mechdb_path}" in out


@pytest.mark.embedding
def test_launch_gui_readonly(embedded_app, tmp_path: pytest.TempPathFactory, capfd):
    """Test the GUI can be launched in read-only mode for an embedded app."""
    mechdb_path = tmp_path / "test_readonly.mechdb"
    embedded_app.save(str(mechdb_path))
    embedded_app.launch_gui(delete_tmp_on_close=False, dry_run=True, readonly=True)
    embedded_app.close()
    out, err = capfd.readouterr()
    assert "--readonly" in out
    assert f"Opened a new mechanical session based on {mechdb_path}" in out


@pytest.mark.embedding
def test_launch_gui_exception(embedded_app):
    """Test an exception is raised when the embedded_app has not been saved yet."""
    # Assert that an exception is raised
    with pytest.raises(Exception):
        embedded_app.launch_gui(delete_tmp_on_close=False)
    embedded_app.close()


def test_launch_gui_no_exe(monkeypatch, tmp_path):
    """Test the executable is looked up directly when ``ansys-mechanical`` can't be started."""
    from ansys.mechanical.core.embedding import ui

    exe = tmp_path / "AnsysWBU.exe"
    calls = []

    def fake_popen(args):
        calls.append(args)
        if len(calls) == 1:
            raise FileNotFoundError("ansys-mechanical")
        return "process"

    class FakeInstallation:
        executable = exe

    warnings = []
    monkeypatch.setattr(ui, "Popen", fake_popen)
    monkeypatch.setattr(ui._installation, "for_version", lambda version: FakeInstallation)
    # The embedding logger only works once Mechanical is initialized.
    monkeypatch.setattr(ui.Logger, "warning", warnings.append)
    monkeypatch.setattr(ui.Logger, "info", lambda msg: None)

    process = ui.UILauncher(readonly=True).graphically_launch_temp(_FakeApp(), "temp.mechdb")

    assert process == "process"
    assert "Failed to launch Mechanical GUI" in warnings[0]
    assert calls[0][0] == "ansys-mechanical"
    assert calls[1] == [
        str(exe),
        "--project-file",
        "temp.mechdb",
        "--graphical",
        "--revision",
        "261",
        "--readonly",
    ]


def test_tempfile_cleanup(monkeypatch, tmp_path):
    """Test cleanup waits for the GUI process, then removes the temporary mechdb and folder."""
    from ansys.mechanical.core.embedding import cleanup_gui as cleanup_gui_module

    temp_file = tmp_path / "tempfiletest.mechdb"
    temp_folder = tmp_path / "tempfiletest_Mech_Files"
    temp_file.touch()
    temp_folder.mkdir()

    # The GUI process is alive for two polls, then exits.
    alive = iter([True, True, False])
    monkeypatch.setattr(cleanup_gui_module.psutil, "pid_exists", lambda pid: next(alive))
    monkeypatch.setattr(cleanup_gui_module.time, "sleep", lambda seconds: None)

    cleanup_gui(1234, temp_file)

    assert next(alive, "exhausted") == "exhausted"
    assert not temp_file.exists()
    assert not temp_folder.exists()


@pytest.mark.embedding_scripts
def test_attribute_error(tmp_path: pytest.TempPathFactory, pytestconfig, rootdir):
    """Test cleanup function to remove the temporary mechdb file and folder."""
    # Change directory to tmp_path
    os.chdir(tmp_path)

    # Get the version
    version = pytestconfig.getoption("ansys_version")

    # Create the Ansys folder in tmp_path and assert it exists
    temp_folder = tmp_path / "Ansys"
    temp_folder.mkdir()
    assert temp_folder.exists()

    # Copy the run_embedded_app.py script to tmp_path
    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"
    tmp_file_script = tmp_path / "run_embedded_app.py"
    shutil.copyfile(embedded_py, tmp_file_script)

    # Run the script and assert the AttributeError is raised
    stdout, stderr = subprocess.Popen(
        [sys.executable, str(tmp_file_script), "--version", version],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).communicate()

    # Assert the AttributeError is raised
    assert "Unable to resolve Mechanical assemblies." in stderr.decode()

    os.chdir(rootdir)


@pytest.mark.embedding
def test_app_execute_script_from_file(embedded_app, rootdir, printer):
    """Test execute_script_from_file method."""
    embedded_app.update_globals(globals())

    printer("Running run_python_error.py")
    error_script_path = Path(rootdir) / "tests" / "scripts" / "run_python_error.py"
    with pytest.raises(Exception) as exc_info:
        # This will throw an exception since no module named test available
        embedded_app.execute_script_from_file(str(error_script_path))
    assert "name 'get_myname' is not defined" in str(exc_info.value)

    printer("Running run_python_success.py")
    success_script_path = Path(rootdir) / "tests" / "scripts" / "run_python_success.py"
    result = embedded_app.execute_script_from_file(str(success_script_path))
    assert result == "test"


@pytest.mark.embedding
def test_app_lock_file_open(embedded_app, tmp_path: pytest.TempPathFactory, caplog):
    """Test the lock file is removed on open if remove_lock=True."""
    embedded_app.DataModel.Project.Name = "PROJECT 1"
    project_file = tmp_path / f"{NamedTemporaryFile().name}.mechdat"
    embedded_app.save_as(str(project_file))
    with pytest.raises(Exception):
        embedded_app.save_as(str(project_file))
    embedded_app.save_as(str(project_file), overwrite=True)

    lock_file = Path(embedded_app.project_directory) / ".mech_lock"

    # Assert the lock file exists after saving it
    assert lock_file.exists()

    # Assert a warning is emitted if the lock file is going to be removed
    with caplog.at_level("WARNING"):
        embedded_app.open(str(project_file), remove_lock=True)

    assert any("Removing the lock file" in message for message in caplog.messages)


@pytest.mark.embedding
def test_app_initialized(embedded_app):
    """Test the app is initialized."""
    assert is_initialized()


@pytest.mark.embedding_scripts
def test_app_not_initialized(run_subprocess, pytestconfig, rootdir):
    """Test the app is not initialized."""
    version = pytestconfig.getoption("ansys_version")
    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"

    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--test_not_initialized",
        ]
    )
    stdout = stdout.decode()

    assert "The app is not initialized" in stdout


@pytest.mark.embedding_scripts
def test_app_start_readonly(run_subprocess, pytestconfig, rootdir, printer):
    """Test the app is started in read-only mode."""
    version = pytestconfig.getoption("ansys_version")
    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"
    printer(f"Testing readonly for version {version}")
    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--test_readonly",
        ]
    )
    stdout = stdout.decode()
    if int(version) < 261:
        assert "The app is not in read-only mode" in stdout
    else:
        assert "The app is started in read-only mode" in stdout


@pytest.mark.minimum_version(261)
@pytest.mark.embedding_scripts
def test_app_start_license(run_subprocess, pytestconfig, rootdir, printer):
    """Test that the app is started with a specific license."""
    version = pytestconfig.getoption("ansys_version")
    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"
    printer(f"Testing start_license for version {version}")
    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--test_start_license",
        ]
    )
    stdout = stdout.decode()
    printer(f"Output:\n{stdout}")
    assert "Ansys Mechanical Enterprise PrepPost" in stdout


@pytest.mark.minimum_version(261)
@pytest.mark.embedding_scripts
def test_app_feature_flags(run_subprocess, pytestconfig, rootdir, printer):
    """Test app feature flags.

    Only supported in 26R1 and later, as arguments are accepted from this version onward.
    """
    version = pytestconfig.getoption("ansys_version")
    embedded_py = Path(rootdir) / "tests" / "scripts" / "run_embedded_app.py"
    printer(f"Testing feature flags for version {version}")
    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
            "--test_feature_flags",
        ]
    )
    stdout = stdout.decode()
    assert "ThermalShells is enabled" in stdout
    assert "MultistageHarmonic is enabled" in stdout

    # Test that feature flags are not enabled by default
    process, stdout, stderr = run_subprocess(
        [
            sys.executable,
            str(embedded_py),
            "--version",
            version,
        ]
    )
    stdout = stdout.decode()
    assert "ThermalShells is enabled" not in stdout
    assert "MultistageHarmonic is enabled" not in stdout


@pytest.mark.parametrize(
    "readonly, feature_flags, start_license, expected",
    [
        (False, [], None, ""),
        (True, [], None, " -readonly"),
        (False, ["ThermalShells"], None, " -featureflags Mechanical.ThermalShells"),
        (
            False,
            ["ThermalShells", "MultistageHarmonic"],
            None,
            " -featureflags Mechanical.ThermalShells;Mechanical.MultistageHarmonic",
        ),
        (False, [], "meba", " -p meba"),
    ],
)
def test_additional_args(readonly, feature_flags, start_license, expected):
    """Test the startup arguments built for 2026 R1 and later."""
    from ansys.mechanical.core.embedding.app import _additional_args

    assert _additional_args(readonly, feature_flags, start_license, 261) == expected


def test_additional_args_warns_when_license_given_with_readonly(monkeypatch):
    """Test that start_license is still passed, with a warning, when readonly is set."""
    from ansys.mechanical.core.embedding import app

    warnings = []
    monkeypatch.setattr(app.LOG, "warning", warnings.append)

    assert app._additional_args(True, [], "meba", 261) == " -readonly -p meba"
    assert any("start_license argument is ignored" in w for w in warnings)


@pytest.mark.parametrize("version", [242, 251, 252])
def test_additional_args_ignored_before_2026_r1(monkeypatch, version):
    """Test that startup arguments are dropped, with a warning, before 2026 R1."""
    from ansys.mechanical.core.embedding import app

    warnings = []
    monkeypatch.setattr(app.LOG, "warning", warnings.append)

    assert app._additional_args(True, ["ThermalShells"], "meba", version) == ""
    assert any("only supported with version 2026R1 and later" in w for w in warnings)
