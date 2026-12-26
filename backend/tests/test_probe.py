import asyncio
import socket
from typing import Any

import httpcore2
import pytest

from app import probe as probe_module
from app.probe import ProbeResult, is_public, probe

OK = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"


async def run_probe(url: str, **options: Any) -> ProbeResult:
    defaults: dict[str, Any] = {
        "timeout_ms": 2000,
        "expected_status_min": 200,
        "expected_status_max": 299,
        "private_hosts": {"127.0.0.1", "service.test"},
    }
    return await probe(url, **(defaults | options))


def probe_server(
    chunks: list[bytes], url: str = "http://127.0.0.1:{port}/", delay: float = 0, **options: Any
) -> tuple[ProbeResult, list[bytes]]:
    """Probe a real local server that sends the given bytes. Also returns the requests it got."""
    requests = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            requests.append(await reader.read(4096))
            for chunk in chunks:
                writer.write(chunk)
                await writer.drain()
                await asyncio.sleep(delay)
        except ConnectionError:
            pass  # The probe hung up first, as it should on a timeout.
        finally:
            writer.close()

    async def scenario() -> ProbeResult:
        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        result = await run_probe(url.format(port=port), **options)
        server.close()
        return result

    return asyncio.run(scenario()), requests


def test_expected_status_is_up() -> None:
    result, requests = probe_server([OK], url="http://127.0.0.1:{port}/health?a=1")
    assert (result.outcome, result.http_status, result.error_code) == ("UP", 200, None)
    assert requests[0].startswith(b"GET /health?a=1 HTTP/1.1\r\nHost: 127.0.0.1:")


@pytest.mark.parametrize("status", [404, 500])
def test_unexpected_status_is_down(status: int) -> None:
    result, _ = probe_server([b"HTTP/1.1 %d X\r\nContent-Length: 0\r\n\r\n" % status])
    assert (result.outcome, result.http_status) == ("DOWN", status)
    assert result.error_code == "unexpected_status"


def test_redirects_are_reported_but_never_followed() -> None:
    redirect = (
        b"HTTP/1.1 302 Found\r\nLocation: http://169.254.169.254/\r\nContent-Length: 0\r\n\r\n"
    )
    result, requests = probe_server([redirect])
    assert (result.outcome, result.http_status) == ("DOWN", 302)
    assert len(requests) == 1
    result, _ = probe_server([redirect], expected_status_max=399)
    assert result.outcome == "UP"


def test_silent_server_times_out() -> None:
    result, _ = probe_server([b""], delay=1, timeout_ms=200)
    assert (result.outcome, result.error_code) == ("DOWN", "timeout")
    assert 200 <= result.duration_ms < 900


def test_slow_drip_cannot_outlast_the_timeout() -> None:
    drip = [b"HTTP/1.1 200 OK\r\n"] + [b"X-Drip: 1\r\n"] * 20
    result, _ = probe_server(drip, delay=0.05, timeout_ms=300)
    assert (result.outcome, result.error_code) == ("DOWN", "timeout")
    assert result.duration_ms < 900


def test_large_body_is_not_downloaded() -> None:
    headers = b"HTTP/1.1 200 OK\r\nContent-Length: 1000000000\r\n\r\n"
    result, _ = probe_server([headers, b"x" * 1000, b""], delay=0.3)
    assert result.outcome == "UP"
    assert result.duration_ms < 300


def test_garbage_response() -> None:
    result, _ = probe_server([b"not http\r\n\r\n"])
    assert (result.outcome, result.error_code) == ("DOWN", "invalid_response")


def test_broken_tls() -> None:
    result, _ = probe_server([b"this is not a TLS handshake"], url="https://127.0.0.1:{port}/")
    assert (result.outcome, result.error_code) == ("DOWN", "tls_error")


def test_connection_refused() -> None:
    result = asyncio.run(run_probe("http://127.0.0.1:1/"))
    assert (result.outcome, result.error_code) == ("DOWN", "connection_failed")


def test_unknown_host(monkeypatch: pytest.MonkeyPatch) -> None:
    async def not_found(host: str, port: int) -> list[str]:
        raise socket.gaierror

    monkeypatch.setattr(probe_module, "resolve", not_found)
    result = asyncio.run(run_probe("http://missing.test/"))
    assert (result.outcome, result.error_code) == ("DOWN", "dns_error")


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",  # noqa: S104
        "224.0.0.1",
        "::",
        "::1",
        "fe80::1",
        "fd00::1",
        "ff0e::1",
        "::ffff:127.0.0.1",
        "64:ff9b::7f00:1",
        "2002:7f00:1::",
    ],
)
def test_non_public_addresses(address: str) -> None:
    assert not is_public(address)


@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700::1111"])
def test_public_addresses(address: str) -> None:
    assert is_public(address)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "[::1]", "2130706433", "0x7f.1"])
def test_private_targets_never_receive_a_connection(host: str) -> None:
    result, requests = probe_server([OK], url=f"http://{host}:{{port}}/", private_hosts=())
    assert (result.outcome, result.error_code) == ("ERROR", "blocked_target")
    assert requests == []


def test_one_private_address_among_public_ones_blocks_the_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mixed(host: str, port: int) -> list[str]:
        return ["8.8.8.8", "10.0.0.1"]

    monkeypatch.setattr(probe_module, "resolve", mixed)
    assert asyncio.run(run_probe("http://mixed.test/")).error_code == "blocked_target"


def test_dns_rebinding_cannot_change_the_address_after_the_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = iter([["8.8.8.8"], ["127.0.0.1"]])
    connected = []

    async def rebinding(host: str, port: int) -> list[str]:
        return next(answers)

    async def connect(self: object, host: str, port: int, **_: object) -> None:
        connected.append(host)
        raise httpcore2.ConnectError

    monkeypatch.setattr(probe_module, "resolve", rebinding)
    monkeypatch.setattr(httpcore2.AnyIOBackend, "connect_tcp", connect)
    asyncio.run(run_probe("http://rebind.test/"))
    assert connected == ["8.8.8.8"]


def test_falls_back_to_the_next_address(monkeypatch: pytest.MonkeyPatch) -> None:
    async def two(host: str, port: int) -> list[str]:
        return ["127.0.0.2", "127.0.0.1"]  # Nothing listens on the first one.

    monkeypatch.setattr(probe_module, "resolve", two)
    result, _ = probe_server([OK], url="http://service.test:{port}/")
    assert result.outcome == "UP"
