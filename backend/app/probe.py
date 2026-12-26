"""Make one HTTP request to a monitored URL without letting it reach private networks."""

import asyncio
import socket
import ssl
import time
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from ipaddress import ip_address, ip_network
from typing import Any, Literal

import httpcore2

NAT64 = ip_network("64:ff9b::/96")  # Can carry any IPv4 address, private ones included.


class BlockedTarget(Exception):
    pass


@dataclass(frozen=True)
class ProbeResult:
    # UP: expected status. DOWN: the service failed. ERROR: we refused to make the request,
    # which says nothing about the service.
    outcome: Literal["UP", "DOWN", "ERROR"]
    duration_ms: int
    http_status: int | None = None
    error_code: str | None = None


def is_public(address: str) -> bool:
    ip = ip_address(address)
    return ip.is_global and not ip.is_multicast and ip not in NAT64


def is_tls(error: BaseException | None) -> bool:
    """The network libraries wrap the original error, sometimes more than once."""
    while error:
        if isinstance(error, ssl.SSLError):
            return True
        error = error.__cause__ or error.__context__
    return False


async def resolve(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    found = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(entry[4][0]) for entry in found]


class GuardedBackend(httpcore2.AsyncNetworkBackend):
    """Checks addresses where the connection is made.

    The host is looked up once and the connection goes to the address that was checked, so a
    DNS answer that changes in between (DNS rebinding) cannot redirect it.
    """

    def __init__(self, private_hosts: Collection[str]) -> None:
        self._private_hosts = private_hosts
        self._backend = httpcore2.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore2.AsyncNetworkStream:
        addresses = await resolve(host, port)
        if host not in self._private_hosts and not all(map(is_public, addresses)):
            raise BlockedTarget
        for address in addresses[:-1]:
            try:
                return await self._backend.connect_tcp(address, port)
            except httpcore2.ConnectError:
                continue
        return await self._backend.connect_tcp(addresses[-1], port)


async def probe(
    url: str,
    *,
    timeout_ms: int,
    expected_status_min: int,
    expected_status_max: int,
    private_hosts: Collection[str] = (),
) -> ProbeResult:
    """Time from the start of the DNS lookup until the response headers arrive.

    Redirects are not followed and the body is not read.
    """
    started = time.monotonic()

    def result(outcome: Literal["UP", "DOWN", "ERROR"], **details: Any) -> ProbeResult:
        return ProbeResult(outcome, round((time.monotonic() - started) * 1000), **details)

    try:
        # One deadline for everything, so a server cannot stay "alive" by sending byte by byte.
        async with (
            asyncio.timeout(timeout_ms / 1000),
            httpcore2.AsyncConnectionPool(
                ssl_context=ssl.create_default_context(),
                network_backend=GuardedBackend(private_hosts),
            ) as pool,
            pool.stream(
                "GET", url, headers={"User-Agent": "DeployWatch", "Connection": "close"}
            ) as response,
        ):
            if expected_status_min <= response.status <= expected_status_max:
                return result("UP", http_status=response.status)
            return result("DOWN", http_status=response.status, error_code="unexpected_status")
    except BlockedTarget:
        return result("ERROR", error_code="blocked_target")
    except TimeoutError:
        return result("DOWN", error_code="timeout")
    except socket.gaierror:
        return result("DOWN", error_code="dns_error")
    except httpcore2.ProtocolError:
        return result("DOWN", error_code="invalid_response")
    except httpcore2.NetworkError as exc:
        return result("DOWN", error_code="tls_error" if is_tls(exc) else "connection_failed")
