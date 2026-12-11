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

"""Convenience CLI to run mechanical."""

import asyncio
from asyncio.subprocess import PIPE
import os
from pathlib import Path
import sys

import ansys.tools.common.path as atp
import click

from ansys.mechanical.core import _installation
from ansys.mechanical.core._capabilities import Capabilities
from ansys.mechanical.core._welcome import render_welcome
from ansys.mechanical.core.embedding.appdata import UniqueUserProfile
from ansys.mechanical.core.feature_flags import get_command_line_arguments, get_feature_flag_names

DRY_RUN = False
"""Dry run constant."""

# TODO : add logging options (reuse env var based logging initialization)
# TODO : add timeout


async def _read_and_display(cmd, env, do_display: bool):
    """Read command's stdout and stderr and display them as they are processed."""
    # start process
    process = await asyncio.create_subprocess_exec(*cmd, stdout=PIPE, stderr=PIPE, env=env)
    # read child's stdout/stderr concurrently
    stdout: list[bytes] = []
    stderr: list[bytes] = []  # stderr, stdout buffers

    if process.stdout is None or process.stderr is None:
        raise RuntimeError("Process streams not available.")

    tasks = {
        asyncio.Task(process.stdout.readline()): (stdout, process.stdout, sys.stdout.buffer),
        asyncio.Task(process.stderr.readline()): (stderr, process.stderr, sys.stderr.buffer),
    }
    while tasks:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            raise RuntimeError("Subprocess read failed: No tasks completed.")
        for future in done:
            buf, stream, display = tasks.pop(future)
            line = future.result()
            if line:  # not EOF
                buf.append(line)  # save for later
                if do_display:
                    display.write(line)  # display in terminal
                # schedule to read the next line
                tasks[asyncio.Task(stream.readline())] = buf, stream, display

    # wait for the process to exit
    rc = await process.wait()
    return rc, process, b"".join(stdout), b"".join(stderr)


def _run(args, env, check=False, display=False):
    if os.name == "nt":
        loop = asyncio.ProactorEventLoop()  # for subprocess' pipes on Windows
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        rc, process, *output = loop.run_until_complete(_read_and_display(args, env, display))
        if rc and check:
            sys.exit(f"child failed with '{rc}' exit code")
    finally:
        loop.close()
    return process, output


def _cli_impl(
    project_file: str | None = None,
    port: int = 0,
    debug: bool = False,
    input_script: str | None = None,
    script_args: str | None = None,
    exe: str | None = None,
    version: int | None = None,
    graphical: bool = False,
    show_welcome_screen: bool = False,
    private_appdata: bool = False,
    exit: bool = False,
    features: str | None = None,
    enginetype: str | None = None,
    transport_mode: str | None = None,
    grpc_host: str | None = None,
    certs_dir: str | None = None,
    readonly: bool = False,
    installation: _installation.Installation | None = None,
):
    if project_file and input_script:
        raise click.ClickException("Cannot open a project file *and* run a script.")

    if (not graphical) and project_file:
        raise click.ClickException("Cannot open a project file in batch mode.")

    if port:
        if project_file:
            raise click.ClickException("Cannot open in server mode with a project file.")
        if input_script:
            raise click.ClickException("Cannot open in server mode with an input script.")

    if not input_script and script_args:
        raise click.ClickException("Cannot add script arguments without an input script.")

    if enginetype and not input_script:
        raise click.ClickException("Cannot specify engine type without an input script (-i).")

    if enginetype and enginetype not in ["ironpython", "cpython"]:
        raise click.ClickException(
            f"Invalid engine type '{enginetype}'. Valid options are: ironpython, cpython"
        )

    supports_grpc = False
    if port:
        if installation is not None:
            supports_grpc = installation.secure_grpc
        elif version:
            # Without an installation there is no builddate.txt to read, so only
            # releases where every build supports secure gRPC qualify.
            supports_grpc = Capabilities(version).grpc_service_pack == 0

    # Validate and set defaults for gRPC options
    if port:
        detected_version = version

        # Check if version supports advanced gRPC features
        if not supports_grpc:
            # For versions without service pack, only insecure mode is allowed
            if transport_mode and transport_mode != "insecure":
                version_str = f"Version {detected_version}" if detected_version else "This version"
                raise click.ClickException(
                    f"{version_str} does not support {transport_mode} transport mode. "
                    "Only 'insecure' mode is available. "
                    "Update to Service Pack 04+ for secure options."
                )
            # Default to insecure mode for legacy versions
            if not transport_mode:
                transport_mode = "insecure"
                if detected_version:
                    from ansys.mechanical.core.misc import get_service_pack_message

                    sp_msg = get_service_pack_message(detected_version)
                    print(
                        f"Warning: Version {detected_version} does not support secure gRPC. "
                        f"Secure gRPC is recommended for enhanced security."
                        f"{sp_msg} Falling back to insecure mode."
                    )
                else:
                    print("Warning: Unable to detect version. Falling back to insecure mode.")

        # Set defaults for supported versions
        if supports_grpc:
            # Set default transport mode if not provided
            if not transport_mode:
                if os.name == "nt":
                    transport_mode = "wnua"
                else:
                    # On Linux, default to insecure if certs not provided, mtls if certs provided
                    transport_mode = "mtls" if certs_dir else "insecure"

            # Validate transport mode availability per OS
            if os.name != "nt" and transport_mode == "wnua":
                raise click.ClickException(
                    "'wnua' transport mode is not available on Linux. "
                    "Available options: 'mtls', 'insecure'"
                )

            # Set default host for all transport modes (always set a default)
            if not grpc_host:
                grpc_host = "localhost"

            # Validate transport mode requirements
            if transport_mode == "mtls" and not certs_dir:
                certs_dir = "certs"  # Default certs directory if not provided

            # Validate certificates directory exists and contains required files
            if transport_mode == "mtls" and certs_dir:
                certs_path = Path(certs_dir)

                # Check if directory exists
                if not certs_path.exists():
                    raise click.ClickException(
                        f"Certificates directory does not exist: {certs_dir}\n"
                        "Please provide a valid directory containing TLS certificates."
                    )

                if not certs_path.is_dir():
                    raise click.ClickException(
                        f"Certificates path is not a directory: {certs_dir}\n"
                        "Please provide a valid directory containing TLS certificates."
                    )

                # Certificate validation will be handled by grpc channel creation

    # Validate that gRPC options are only used with port
    if not port and (transport_mode or grpc_host or certs_dir):
        raise click.ClickException(
            "gRPC options (--transport-mode, --grpc-host, --certs-dir) "
            "can only be used with --port."
        )

    if script_args:
        if '"' in script_args:
            raise click.ClickException(
                "Cannot have double quotes around individual arguments in the --script-args string."
            )

    # If the input_script and port are missing in batch mode, raise an exception
    if (not graphical) and (input_script is None) and (not port):
        raise click.ClickException(
            "An input script, -i, or port, --port, are required in batch mode."
        )

    args = [exe, "-DSApplet"]
    if (not graphical) or (not show_welcome_screen):
        args.append("-AppModeMech")

    if not graphical:
        args.append("-b")

    env: dict[str, str] = os.environ.copy()
    if debug:
        env["WBDEBUG_STOP"] = "1"

    if port:
        args.append("-grpc")
        args.append(str(port))

        # Only add advanced gRPC options if version supports them
        if supports_grpc:
            # Add transport mode
            args.append("--transport-mode")
            args.append(transport_mode)

            # Add gRPC host (only if not None)
            if grpc_host is not None:
                args.append("--grpc-host")
                args.append(grpc_host)

            # Add certs directory if provided (required for mtls)
            if certs_dir:
                args.append("--certs-dir")
                args.append(certs_dir)

    if readonly and graphical:
        args.append("-readonly")

    if project_file:
        args.append("-file")
        args.append(project_file)

    if input_script:
        args.append("-script")
        args.append(input_script)

    if script_args:
        args.append("-ScriptArgs")
        args.append(f'"{script_args}"')

    if (not graphical) and input_script:
        exit = True

    if exit and input_script:
        args.append("-x")

    profile: UniqueUserProfile = None
    if private_appdata:
        new_profile_name = f"Mechanical-{os.getpid()}"
        profile = UniqueUserProfile(new_profile_name, dry_run=DRY_RUN)
        profile.update_environment(env)

    if not DRY_RUN:
        version_name = atp.SUPPORTED_ANSYS_VERSIONS.get(version, version)
        if graphical:
            mode = "Graphical"
        else:
            mode = "Batch"
        print(f"Starting Ansys Mechanical version {version_name} in {mode} mode...")
        if port:
            # TODO : Mechanical doesn't write anything to the stdout in grpc mode
            #        when logging is off.. Ideally we let Mechanical write it, so
            #        the user only sees the message when the server is ready.
            print(f"Serving on port {port}")

            if not supports_grpc:
                print("Transport mode: insecure (legacy - no advanced gRPC support)")
                print("Using insecure connection - no authentication or encryption")
            else:
                print(f"Transport mode: {transport_mode}")
                print(f"gRPC host: {grpc_host}")
                if certs_dir:
                    print(f"Certificates directory: {certs_dir}")
                elif transport_mode == "mtls":
                    print("Warning: mtls mode requires --certs-dir to be specified")

                # Provide helpful information about the configuration
                if transport_mode == "wnua":
                    print(
                        "Using Windows Named User Authentication (wnua) - certificates not required"
                    )
                elif transport_mode == "insecure":
                    print("Using insecure connection - no authentication or encryption")
                elif transport_mode == "mtls":
                    if certs_dir:
                        print("Using mutual TLS (mtls) with certificate-based authentication")
                    else:
                        print("ERROR: mtls mode requires certificate directory to be specified")

                # Show OS-specific information
                if os.name != "nt":
                    print(
                        "Note: On Linux, only 'mtls' and 'insecure' transport modes are available"
                    )

    if features is not None:
        args.extend(get_command_line_arguments(features.split(";")))

    if enginetype and input_script:
        args.append("-engineType")
        args.append(enginetype)

    if DRY_RUN:
        return args, env
    else:
        print(args)
        _run(args, env, False, True)

    if private_appdata:
        profile.cleanup()


def _show_info(ctx: click.Context, _param: click.Parameter, value: bool) -> None:
    if not value or ctx.resilient_parsing:
        return
    render_welcome()
    ctx.exit()


@click.command()
@click.help_option("--help", "-h")
@click.option(
    "--info",
    is_flag=True,
    is_eager=True,
    expose_value=False,
    callback=_show_info,
    help="Show the PyMechanical welcome screen with system information and exit.",
)
@click.option(
    "-p",
    "--project-file",
    default=None,
    help="Opens Mechanical project file (.mechdb). Cannot be mixed with -i",
)
@click.option(
    "--private-appdata",
    default=None,
    is_flag=True,
    help="Make the appdata folder private.\
 This enables you to run parallel instances of Mechanical.",
)
@click.option(
    "--port",
    type=int,
    help="Start mechanical in server mode with the given port number",
)
@click.option(
    "--transport-mode",
    type=click.Choice(["wnua", "mtls", "insecure"], case_sensitive=False),
    default=None,
    help="Transport mode for gRPC connection. Default: 'wnua' on Windows, 'mtls' on Linux. "
    "Note: 'wnua' is only available on Windows; Linux supports 'mtls' and 'insecure' only",
)
@click.option(
    "--grpc-host",
    type=str,
    default=None,
    help="Host for gRPC connection. Defaults to 'localhost' for 'wnua' and 'insecure' modes",
)
@click.option(
    "--certs-dir",
    type=str,
    default=None,
    help="Directory containing certificates. Required for 'mtls' mode",
)
@click.option(
    "--features",
    type=str,
    default=None,
    help=f"Beta feature flags to set, as a semicolon delimited list.\
 Options: {get_feature_flag_names()}",
)
@click.option(
    "--enginetype",
    type=click.Choice(["ironpython", "cpython"], case_sensitive=False),
    default=None,
    help="Engine type to use with input scripts. Only applicable for version 261 "
    "when used with -i/--input-script."
    "Default is 'ironpython'.",
)
@click.option(
    "-i",
    "--input-script",
    default=None,
    help="Name of the input Python script. Cannot be mixed with -p",
)
@click.option(
    "--script-args",
    default=None,
    help='Arguments to pass into the --input-script, -i. \
Write the arguments as a string, with each argument \
separated by a comma. For example, --script-args "arg1,arg2" \
This can only be used with the --input-script argument.',
)
@click.option(
    "--exit",
    is_flag=True,
    default=None,
    help="Exit the application after running an input script. \
You can only use this command with --input-script argument (-i). \
The command defaults to true you are not running the application in graphical mode. \
The ``exit`` command is only supported in version 2024 R1 or later.",
)
@click.option(
    "-s",
    "--show-welcome-screen",
    is_flag=True,
    default=False,
    help="Show the welcome screen, where you can select the file to open.\
 Only affects graphical mode",
)
@click.option(
    "--debug",
    is_flag=True,
    default=False,
    help="Show a debug dialog right when the process starts.",
)
@click.option(
    "-r",
    "--revision",
    default=None,
    type=int,
    help='Ansys Revision number, e.g. "252" or "261". If none is specified\
, uses the default from ansys-tools-path',
)
@click.option(
    "-g",
    "--graphical",
    is_flag=True,
    default=False,
    help="Graphical mode",
)
@click.option(
    "--readonly",
    is_flag=True,
    default=False,
    help="Open Mechanical in read-only mode (graphical mode only).",
)
def cli(
    project_file: str,
    port: int,
    debug: bool,
    input_script: str,
    script_args: str,
    revision: int,
    graphical: bool,
    show_welcome_screen: bool,
    private_appdata: bool,
    exit: bool,
    features: str,
    enginetype: str,
    transport_mode: str,
    grpc_host: str,
    certs_dir: str,
    readonly: bool,
):
    """CLI tool to run mechanical.

    USAGE:

    The following example demonstrates the main use of this tool:

        $ ansys-mechanical -r 261 -g

        Starting Ansys Mechanical version 2026R1 in graphical mode...

    Show the PyMechanical welcome screen with system information:

        $ ansys-mechanical --info
    """
    installation = _installation.find(revision, prefer_locator=True)
    if installation is None:
        raise click.ClickException(
            "Mechanical installation not found. Set the AWP_ROOT<version> environment variable "
            "or save the path with: save-ansys-path --name mechanical /path/to/.workbench"
        )
    exe = str(installation.executable)
    version = installation.version
    # Validate enginetype usage - must be used with input script and version 261
    if enginetype and enginetype != "ironpython" and not installation.capabilities.cpython_engine:
        raise click.ClickException(
            "--enginetype option for cpython is only applicable for version 261 or later."
        )

    return _cli_impl(
        project_file,
        port,
        debug,
        input_script,
        script_args,
        exe,
        version,
        graphical,
        show_welcome_screen,
        private_appdata,
        exit,
        features,
        enginetype,
        transport_mode,
        grpc_host,
        certs_dir,
        readonly,
        installation,
    )
