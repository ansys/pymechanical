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

"""Testing of log module."""

import logging as deflogging  # Default logging
import re

import pytest

from ansys.mechanical.core import (
    LOG,  # Global logger
    logging,
)

## Notes
# Use the next fixtures for:
# - capfd: for testing console printing.
# - caplog: for testing logging printing.

LOG_LEVELS = {
    "CRITICAL": 50,
    "ERROR": 40,
    "WARNING": 30,
    "INFO": 20,
    "DEBUG": 10,
}

_MISSING = object()


@pytest.fixture(autouse=True)
def restore_global_logger():
    """Restore the global ``LOG`` levels and handlers after each test.

    ``LOG`` is a module-level singleton, so level changes and file handlers
    added by one test would otherwise leak into every later test.
    """
    logger_level = LOG.logger.level
    # ``LOG.level`` only exists once ``LOG.setLevel`` has been called.
    level_attr = LOG.__dict__.get("level", _MISSING)
    handlers = list(LOG.logger.handlers)
    handler_levels = [h.level for h in handlers]
    file_handler = LOG.file_handler
    yield
    for handler in LOG.logger.handlers[:]:
        if handler not in handlers:
            LOG.logger.removeHandler(handler)
            handler.close()
    for handler, level in zip(handlers, handler_levels):
        handler.setLevel(level)
    LOG.logger.setLevel(logger_level)
    if level_attr is _MISSING:
        LOG.__dict__.pop("level", None)
    else:
        LOG.level = level_attr
    LOG.file_handler = file_handler


def fake_record(
    logger,
    msg="This is a message",
    instance_name="172.1.1.1:10000",
    handler_index=0,
    name_logger=None,
    level=deflogging.DEBUG,
    filename="fn",
    lno=0,
    args=(),
    exc_info=None,
    extra=None,
):
    """
    Fake log records using the format from the logger handler.

    Parameters
    ----------
    logger : logging.Logger
        A logger object with at least a handler.
    msg : str, optional
        Message to include in the log record. By default 'This is a message'
    instance_name : str, optional
        Name of the instance. By default '172.1.1.1:10000'
    handler_index : int, optional
        Index of the selected handler in case you want to test a handler different than
        the first one. By default 0
    level : int, optional
        Logging level, by default deflogging.DEBUG
    filename : str, optional
        Name of the file name. [FAKE]. By default 'fn'
    lno : int, optional
        Line where the fake log is recorded [FAKE]. By default 0
    args : tuple, optional
        Other arguments. By default ()
    exc_info : [type], optional
        Exception information. By default None
    extra : dict, optional
        Extra arguments, one of them should be 'instance_name'. By default {}
    """
    sinfo = None
    if not name_logger:
        name_logger = logger.name

    extra = dict(extra or {})
    if "instance_name" not in extra.keys():
        extra["instance_name"] = instance_name

    record = logger.makeRecord(
        name_logger,
        level,
        filename,
        lno,
        msg,
        args=args,
        exc_info=exc_info,
        extra=extra,
        sinfo=sinfo,
    )
    handler = logger.handlers[handler_index]
    return handler.format(record)


def test_global_logger_exist():
    """Test for global logger existence."""
    assert LOG.logger is not None
    assert isinstance(LOG.logger, deflogging.Logger)
    assert LOG.logger.name == "pymechanical_global"


def test_global_logger_has_handlers():
    """Test for global logger handlers."""
    assert hasattr(LOG, "file_handler")
    assert hasattr(LOG, "std_out_handler")
    assert LOG.logger.hasHandlers()
    assert LOG.file_handler or LOG.std_out_handler  # at least a handler is not empty


def test_global_logger_logging(caplog):
    """Test for global logger logging."""
    LOG.logger.setLevel("DEBUG")
    LOG.std_out_handler.setLevel("DEBUG")
    for each_log_name, each_log_number in LOG_LEVELS.items():
        msg = f"This is an {each_log_name} message."
        LOG.logger.log(each_log_number, msg)
        # Make sure we are using the right logger, the right level and message.
        assert caplog.record_tuples[-1] == (
            "pymechanical_global",
            each_log_number,
            msg,
        )


def test_global_logger_debug_mode():
    """Test for global logger debug mode."""
    LOG.logger.setLevel("DEBUG")
    assert LOG.logger.level == deflogging.DEBUG


def test_global_logger_exception_handling(caplog):
    """Test that an error logged before raising is captured."""
    exc = "Unexpected exception"
    with caplog.at_level(logging.ERROR):
        with pytest.raises(Exception, match=exc):
            LOG.error(exc)  # Log the exception before raising
            raise Exception(exc)

    assert exc in caplog.text


@pytest.mark.parametrize(
    "threshold",
    [deflogging.DEBUG, deflogging.INFO, deflogging.WARN, deflogging.ERROR, deflogging.CRITICAL],
)
def test_global_logger_debug_levels(caplog, threshold):
    """Test that only messages at or above the threshold level are recorded."""
    with caplog.at_level(threshold, LOG.logger.name):
        for each_log_name, each_log_number in LOG_LEVELS.items():
            LOG.logger.log(each_log_number, f"This is an {each_log_name} message.")

    recorded = [(name, level) for name, level, _ in caplog.record_tuples]
    expected = [
        ("pymechanical_global", number) for number in LOG_LEVELS.values() if number >= threshold
    ]
    assert recorded == expected


def test_global_logger_format():
    # Since we cannot read the format of our logger, because pytest just don't
    # show the console output or if it does, it formats the logger with its
    # own formatter, we are going to check the logger handlers and output by faking a record.
    # This method is not super robust, since we are input fake data to ``logging.makeRecord``.
    # There are things such as filename or class that we cannot evaluate without going
    # into the code.
    """Test for global logger format."""
    assert "instance" in logging.FILE_MSG_FORMAT
    assert "instance" in logging.STDOUT_MSG_FORMAT

    log = fake_record(
        LOG.logger,
        msg="This is a message",
        level=deflogging.DEBUG,
        extra={"instance_name": "172.1.1.1"},
    )
    assert re.findall(r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}", log)
    assert "DEBUG" in log
    assert "This is a message" in log


@pytest.mark.remote_session_launch
def test_instance_logger_format(mechanical):
    # Since we cannot read the format of our logger, because pytest just dont show the
    # console output or     # if it does, it formats the logger with its own formatter,
    # we are going to check the logger handlers and output by faking a record.
    # This method is not super robust, since we are input fake data to ``logging.makeRecord``.
    # There are things such as filename or class that we cannot evaluate without going
    # into the code.
    """Test for instance logger format."""
    log = fake_record(
        mechanical._log.logger,
        msg="This is a message",
        level=deflogging.DEBUG,
        extra={"instance_name": "172.1.1.1"},
    )
    assert re.findall(r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}", log)
    assert "DEBUG" in log
    assert "This is a message" in log


def test_global_methods(caplog):
    """Test for global logging methods."""
    LOG.logger.setLevel("DEBUG")
    LOG.std_out_handler.setLevel("DEBUG")

    msg = "This is a debug message"
    LOG.debug(msg)
    assert msg in caplog.text

    msg = "This is an info message"
    LOG.info(msg)
    assert msg in caplog.text

    msg = "This is a warning message"
    LOG.warning(msg)
    assert msg in caplog.text

    msg = "This is an error message"
    LOG.error(msg)
    assert msg in caplog.text

    msg = "This is a critical message"
    LOG.critical(msg)
    assert msg in caplog.text

    msg = 'This is a 30 message using "log"'
    LOG.log(30, msg)
    assert msg in caplog.text


def test_log_to_file(tmp_path):
    """Test writing the global logger to a file at the default and at DEBUG level."""
    file_path = tmp_path / "instance.log"

    LOG.logger.setLevel("ERROR")
    LOG.std_out_handler.setLevel("ERROR")
    LOG.log_to_file(str(file_path))

    LOG.error("error at ERROR level")
    LOG.debug("debug at ERROR level")
    text = file_path.read_text()

    assert "error at ERROR level" in text
    assert "debug at ERROR level" not in text
    assert "DEBUG" not in text

    LOG.logger.setLevel("DEBUG")
    for each_handler in LOG.logger.handlers:
        each_handler.setLevel("DEBUG")

    messages = {
        LOG.error: "error at DEBUG level",
        LOG.warning: "warning at DEBUG level",
        LOG.info: "info at DEBUG level",
        LOG.debug: "debug at DEBUG level",
    }
    for log, msg in messages.items():
        log(msg)
    text = file_path.read_text()

    for msg in messages.values():
        assert msg in text


@pytest.mark.remote_session_launch
def test_log_instance_name(mechanical):
    """Verify we can access via an instance name."""
    assert LOG[mechanical.name] is mechanical._log

    with pytest.raises(KeyError):
        LOG[mechanical.name + "something"]


@pytest.mark.remote_session_launch
def test_instance_log_to_file(mechanical, tmp_path):
    """Test writing an instance logger to a file, and that disabling logging stops writes."""
    file_path = tmp_path / "instance.log"
    instance_logger = mechanical._log.logger
    logger_level = instance_logger.level
    handler_levels = {h: h.level for h in instance_logger.handlers}

    mechanical._log.log_to_file(str(file_path))
    file_handler = mechanical._log.file_handler
    try:
        mechanical.log_message("ERROR", "instance error at ERROR level")
        mechanical.log_message("DEBUG", "instance debug at ERROR level")
        text = file_path.read_text()

        assert "instance error at ERROR level" in text
        assert "instance debug at ERROR level" not in text
        assert "DEBUG" not in text

        # Set the logging level to 'DEBUG'; all the logging levels are recorded.
        mechanical._log.setLevel("DEBUG")
        recorded = [
            ("ERROR", "instance error at DEBUG level"),
            ("WARNING", "instance warning at DEBUG level"),
            ("INFO", "instance info at DEBUG level"),
            ("DEBUG", "instance debug at DEBUG level"),
        ]
        for level, msg in recorded:
            mechanical.log_message(level, msg)

        mechanical._disable_logging = True
        not_recorded = [
            (level, f"instance {level.lower()} while logging is disabled")
            for level in ("ERROR", "WARNING", "INFO", "DEBUG")
        ]
        for level, msg in not_recorded:
            mechanical.log_message(level, msg)
    finally:
        mechanical._disable_logging = False
        instance_logger.removeHandler(file_handler)
        file_handler.close()
        mechanical._log.file_handler = None
        instance_logger.setLevel(logger_level)
        for handler, level in handler_levels.items():
            handler.setLevel(level)

    text = file_path.read_text()
    for _, msg in recorded:
        assert msg in text
    for _, msg in not_recorded:
        assert msg not in text


def test_lowercases():
    """Test that ``setLevel`` accepts lowercase level names."""
    for each_loglevel, each_number in LOG_LEVELS.items():
        LOG.setLevel(each_loglevel.lower())
        assert LOG.logger.level == each_number
