# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""The SSH-backed JSON push plug-in, against a paramiko-shaped stand-in.

No network and no paramiko: the plug-in reaches the server through
``_open_ssh_client``, so replacing that is enough to drive every path.
"""

from __future__ import annotations

import json

import pytest

from meridian_commander.filesystems import FileSystemError
from meridian_commander.plugins.json_push import JsonPush


# -- paramiko-shaped stand-ins -------------------------------------------------

class _FakeChannel:
    """A direct-tcpip channel that replays scripted receives."""

    def __init__(self, replies=(), fail_shutdown=False, fail_close=False):
        self.replies = list(replies)
        self.sent = b""
        self.timeout = None
        self.closed = False
        self._fail_shutdown = fail_shutdown
        self._fail_close = fail_close

    def settimeout(self, seconds):
        self.timeout = seconds

    def sendall(self, data):
        self.sent += data

    def shutdown_write(self):
        if self._fail_shutdown:
            raise OSError("half-close not supported")

    def recv(self, size):
        if not self.replies:
            return b""
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        if self._fail_close:
            raise OSError("already gone")
        self.closed = True


class _FakeTransport:
    def __init__(self, channel=None, active=True):
        self.channel = channel
        self._active = active
        self.opened = []

    def is_active(self):
        return self._active

    def open_channel(self, kind, dest, src):
        self.opened.append((kind, dest, src))
        return self.channel


class _FakeClient:
    def __init__(self, channel=None, active=True):
        self.transport = _FakeTransport(channel, active)
        self.closed = False

    def get_transport(self):
        return self.transport

    def close(self):
        self.closed = True


@pytest.fixture
def ssh(monkeypatch):
    """Factory installing a fake ``_open_ssh_client`` and returning the client."""
    opened = []

    def install(client):
        def fake_open(host, username, password, port, key_filename=None):
            opened.append((host, username, password, port, key_filename))
            return client

        monkeypatch.setattr("meridian_commander.filesystems._open_ssh_client",
                            fake_open)
        return opened

    return install


# -- JSON push -----------------------------------------------------------------

def _json_push(ctx, monkeypatch, **config):
    plugin = JsonPush(ctx)
    plugin.config.update({"host": "server", "username": "deploy", **config})
    return plugin


def test_json_push_greeting_when_unconfigured(app, monkeypatch):
    from meridian_commander.plugin_api import PluginContext

    ctx = PluginContext(app=app, own_panel=app.left, other_panel=app.right)
    plugin = JsonPush(ctx)
    plugin.config["host"] = ""
    assert "unconfigured" in plugin.greeting


def test_json_push_greeting_names_the_target(app):
    from meridian_commander.plugin_api import PluginContext

    ctx = PluginContext(app=app, own_panel=app.left, other_panel=app.right)
    plugin = JsonPush(ctx)
    plugin.config.update({"host": "server", "username": "deploy"})
    assert "deploy@server" in plugin.greeting
    assert "127.0.0.1:9000" in plugin.greeting


@pytest.fixture
def ctx(app):
    from meridian_commander.plugin_api import PluginContext

    return PluginContext(app=app, own_panel=app.left, other_panel=app.right)


def test_json_push_needs_configuring(ctx, monkeypatch):
    plugin = JsonPush(ctx)
    plugin.config.update({"host": "", "username": ""})
    with pytest.raises(RuntimeError, match="Not configured"):
        plugin.process("hello")


def test_json_push_sends_text_wrapped_as_json(ctx, ssh, monkeypatch):
    channel = _FakeChannel([b'{"ok": true}', b""])
    client = _FakeClient(channel)
    opened = ssh(client)
    plugin = _json_push(ctx, monkeypatch)

    result = plugin.process("hello there")
    assert json.loads(channel.sent.decode()) == {"input": "hello there"}
    assert opened == [("server", "deploy", None, 22, None)]
    assert result[0] == "<-"
    assert '"ok": true' in "\n".join(result)
    assert channel.closed is True


def test_json_push_sends_a_json_document_as_written(ctx, ssh, monkeypatch):
    channel = _FakeChannel([b"", ])
    ssh(_FakeClient(channel))
    plugin = _json_push(ctx, monkeypatch)
    plugin.process('{"a": 1}')
    assert json.loads(channel.sent.decode()) == {"a": 1}


def test_json_push_ignores_an_empty_line(ctx, monkeypatch):
    plugin = JsonPush(ctx)
    assert plugin.process("   ") is None


def test_json_push_opens_a_channel_to_the_configured_listener(ctx, ssh,
                                                              monkeypatch):
    channel = _FakeChannel([b"", ])
    client = _FakeClient(channel)
    ssh(client)
    plugin = _json_push(ctx, monkeypatch, listener_host="10.0.0.5",
                        listener_port=1234, timeout=5)
    plugin.process("ping")
    kind, dest, _src = client.transport.opened[0]
    assert kind == "direct-tcpip"
    assert dest == ("10.0.0.5", 1234)
    assert channel.timeout == 5.0


def test_json_push_reports_a_silent_listener(ctx, ssh, monkeypatch):
    ssh(_FakeClient(_FakeChannel([b""])))
    plugin = _json_push(ctx, monkeypatch)
    assert plugin.process("ping") == "<- (no reply before timeout)"


def test_json_push_stops_reading_when_the_socket_times_out(ctx, ssh, monkeypatch):
    channel = _FakeChannel([b"partial", TimeoutError("timed out")])
    ssh(_FakeClient(channel))
    plugin = _json_push(ctx, monkeypatch)
    assert plugin.process("ping") == ["<- partial"]


def test_json_push_shows_a_plain_text_reply_line_by_line(ctx, ssh, monkeypatch):
    ssh(_FakeClient(_FakeChannel([b"one\ntwo\n", b""])))
    plugin = _json_push(ctx, monkeypatch)
    assert plugin.process("ping") == ["<- one", "<- two"]


def test_json_push_copes_with_a_channel_that_cannot_half_close(ctx, ssh,
                                                               monkeypatch):
    channel = _FakeChannel([b"ok", b""], fail_shutdown=True, fail_close=True)
    ssh(_FakeClient(channel))
    plugin = _json_push(ctx, monkeypatch)
    assert plugin.process("ping") == ["<- ok"]


def test_json_push_reuses_a_live_connection(ctx, ssh, monkeypatch):
    client = _FakeClient(_FakeChannel([b"", ]))
    opened = ssh(client)
    plugin = _json_push(ctx, monkeypatch)
    plugin.process("one")
    client.transport.channel = _FakeChannel([b"", ])
    plugin.process("two")
    assert len(opened) == 1              # dialled once, used twice


def test_json_push_redials_a_dead_connection(ctx, ssh, monkeypatch):
    dead = _FakeClient(_FakeChannel([b"", ]), active=False)
    opened = ssh(dead)
    plugin = _json_push(ctx, monkeypatch)
    plugin.process("one")
    plugin.process("two")
    assert len(opened) == 2
    assert dead.closed is True


def test_json_push_redials_when_the_transport_has_gone(ctx, ssh, monkeypatch):
    client = _FakeClient(_FakeChannel([b"", ]))
    opened = ssh(client)
    plugin = _json_push(ctx, monkeypatch)
    plugin.process("one")
    client.transport = None
    client.get_transport = lambda: None
    # A transport that goes away between the redial and the channel is
    # reported as the connection event it is, not as an AttributeError about
    # NoneType from dereferencing what get_transport() answered.
    with pytest.raises(FileSystemError, match="SSH connection has closed"):
        plugin.process("two")
    assert len(opened) == 2


def test_json_push_closes_its_connection_on_exit(ctx, ssh, monkeypatch):
    client = _FakeClient(_FakeChannel([b"", ]))
    ssh(client)
    plugin = _json_push(ctx, monkeypatch)
    plugin.process("one")
    plugin.on_exit()
    assert client.closed is True
    assert plugin._client is None
    plugin.on_exit()                     # a second close is harmless
