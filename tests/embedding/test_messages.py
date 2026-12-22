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

"""Message manager test."""

import re
from types import SimpleNamespace

import pytest

from ansys.mechanical.core.embedding.messages import MessageManager


class _FakeMessages(list):
    """Stand-in for Mechanical's message collection (``Count``/``Add``/``Remove``/``Clear``)."""

    @property
    def Count(self):  # noqa: N802
        return len(self)

    def Add(self, msg):  # noqa: N802
        self.append(msg)

    def Remove(self, msg):  # noqa: N802
        self.remove(msg)

    def Clear(self):  # noqa: N802
        self.clear()


@pytest.fixture
def fake_messages():
    """Return a ``MessageManager`` over an in-memory message collection.

    ``MessageManager.__init__`` imports Mechanical's .NET types, so it is
    bypassed here; only the formatting and bookkeeping logic is tested.
    """
    messages = _FakeMessages()
    manager = MessageManager.__new__(MessageManager)
    manager._messages = messages
    manager._app = SimpleNamespace(
        ExtAPI=SimpleNamespace(Application=SimpleNamespace(Messages=messages))
    )
    manager._message_severity = SimpleNamespace(Info="Info", Warning="Warning", Error="Error")
    manager._message = lambda text, severity: SimpleNamespace(
        Severity=severity, DisplayString=text, TimeStamp="2026-01-01"
    )
    return manager


def test_message_manager_str(fake_messages):
    """Test the string form with and without messages."""
    assert str(fake_messages) == "No messages to display."

    fake_messages.add("info", "Info message")
    fake_messages.add("ERROR", "Error message")

    assert str(fake_messages) == "[Info] : Info message\n[Error] : Error message"


def test_message_manager_add_remove(fake_messages):
    """Test adding, indexing, and removing messages."""
    fake_messages.add("info", "Info message")
    fake_messages.add("warning", "Warning message")

    assert len(fake_messages) == 2
    assert fake_messages[1].DisplayString == "Warning message"

    fake_messages.remove(0)
    assert [m.DisplayString for m in fake_messages._messages] == ["Warning message"]

    with pytest.raises(IndexError):
        fake_messages.remove(10)
    with pytest.raises(IndexError):
        fake_messages[-1]
    with pytest.raises(ValueError, match="Invalid severity"):
        fake_messages.add("trace", "Trace message")


def test_message_manager_getitem_empty(fake_messages):
    """Test indexing an empty collection."""
    with pytest.raises(IndexError, match="No messages"):
        fake_messages[0]


def test_message_manager_show_string(fake_messages):
    """Test the filtered, capped string used by ``show``."""
    assert fake_messages._show_string() == "No messages to display."

    fake_messages.add("info", "First message")
    fake_messages.add("error", "Second message")

    assert fake_messages._show_string() == (
        "Severity: Info\nDisplayString: First message\n"
        "Severity: Error\nDisplayString: Second message"
    )
    assert fake_messages._show_string(filter="TimeStamp", max_messages=1) == (
        "TimeStamp: 2026-01-01"
    )
    assert fake_messages._show_string(filter="unknown", max_messages=1) == (
        "unknown: Specified attribute not found."
    )


@pytest.mark.embedding
def test_message_manager(embedded_app):
    """Test the message manager against Mechanical's real message collection.

    Formatting and bookkeeping are covered by the ``fake_messages`` tests above;
    this checks the .NET round trip and the order Mechanical stores messages in.
    """
    messages = embedded_app.messages
    # if license checkout takes time then there is a warning message
    # get added to app. So, clear the messages before starting the test
    messages.clear()
    assert len(messages) == 0
    assert str(messages) == "No messages to display."

    messages.add("info", "First message")
    messages.add("warning", "Second message")
    messages.add("error", "Third message")
    assert len(messages) == 3
    assert "First message" in str(messages)

    # Mechanical stores the newest message first, so max_messages=1 shows the last one added.
    shown = messages._show_string(max_messages=1)
    assert "Third message" in shown
    assert "First message" not in shown

    messages.remove(0)
    assert len(messages) == 2
    messages.clear()
    assert len(messages) == 0


@pytest.mark.embedding
def test_message_get(embedded_app, graphics_test_mechdb_file):
    """Test getting a message."""
    from ansys.mechanical.core.embedding.enum_importer import MessageSeverityType

    with pytest.raises(IndexError):
        embedded_app.messages[10]

    embedded_app.open(graphics_test_mechdb_file)
    _messages = embedded_app.messages
    _msg1 = None
    for _msg in _messages:
        if "Result file missing" in _msg.DisplayString:
            _msg1 = _msg
            break
    assert _msg1 is not None, "Expected message not found in messages"
    assert _msg1.Severity == MessageSeverityType.Warning

    message_str = str(_msg1)
    type_str = "Ansys.Mechanical.Application.Message"
    if embedded_app.version < 252:
        # The __repr__ string of previous versions was the type name
        assert type_str in message_str
    else:
        assert type_str not in message_str

    assert "Result file missing" in _msg1.DisplayString
    assert re.search(r"\d", str(_msg1.TimeStamp))
    assert _msg1.Source is not None
    assert len(_msg1.RelatedObjects) == 0
    assert len(_msg1.Location.Ids) == 0

    with pytest.raises(IndexError):
        embedded_app.messages[10]
