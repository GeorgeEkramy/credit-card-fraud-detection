"""Post a signed message to an address a person typed in, without letting it reach anything private."""

import hashlib
import hmac
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urlsplit

from ..core.errors import InvalidInputError

NOT_PUBLIC = "The address must start with https:// and lead to a public website."
# An IPv6 range that carries an IPv4 address inside, which may be a private one.
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6:
        ip = ip.ipv4_mapped or ip.sixtofour or ip
        if ip.version == 6 and ip in _NAT64:
            return False
    return ip.is_global and not ip.is_multicast


def destination(url: str) -> tuple[str, str, str]:
    """The host, the address to connect to and the path. Raises if the address is not allowed."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise InvalidInputError(NOT_PUBLIC) from None
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise InvalidInputError(NOT_PUBLIC)
    if port not in (None, 443):
        raise InvalidInputError(NOT_PUBLIC)
    try:
        found = socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise InvalidInputError("That web address could not be found. Check the spelling.") from None
    addresses = [info[4][0] for info in found]
    if not all(map(public, addresses)):
        raise InvalidInputError(NOT_PUBLIC)
    path = parts.path or "/"
    return parts.hostname, addresses[0], f"{path}?{parts.query}" if parts.query else path


class _Pinned(http.client.HTTPSConnection):
    """Connects to the address that was checked; TLS still checks the certificate against the name.

    Looking the name up a second time could give a private address (DNS rebinding).
    """

    def __init__(self, host: str, address: str, timeout: float):
        super().__init__(host, 443, timeout=timeout)
        self._address, self._tls = address, ssl.create_default_context()

    def connect(self):
        raw = socket.create_connection((self._address, 443), self.timeout)
        self.sock = self._tls.wrap_socket(raw, server_hostname=self.host)


def signature(secret: str, stamp: int, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()


class HttpsSender:
    def __init__(self, timeout: float = 5.0):
        self._timeout = timeout

    def check(self, url: str) -> None:
        destination(url)

    def send(self, url: str, secret: str, body: bytes) -> bool:
        """Whether the receiver answered with success. Redirects are not followed."""
        stamp = int(time.time())
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Sentinel-Webhook",
            "X-Sentinel-Timestamp": str(stamp),
            "X-Sentinel-Signature": signature(secret, stamp, body),
        }
        try:
            host, address, path = destination(url)  # again: the name may point elsewhere by now
            connection = _Pinned(host, address, self._timeout)
            try:
                connection.request("POST", path, body, headers)
                return 200 <= connection.getresponse().status < 300
            finally:
                connection.close()
        except (InvalidInputError, OSError, http.client.HTTPException, ValueError):
            return False
