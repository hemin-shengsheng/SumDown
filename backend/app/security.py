import ipaddress
import re
from urllib.parse import urlparse
from urllib.request import urlsplit

_PRIVATE_RE = re.compile(
    r"^(10\.|192\.168\.|127\.|0\.0\.0\.0$|169\.254\.|172\.(1[6-9]|2\d|3[0-1])\.|localhost$|\[::1\]$)",
    re.I,
)


class URLNotAllowedError(ValueError):
    pass


def validate_public_http_url(raw: str, allowed_hosts: frozenset[str] | None = None) -> str:
    raw = (raw or "").strip()
    if not raw:
        raise URLNotAllowedError("URL 不能为空")

    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https"):
        raise URLNotAllowedError("仅支持 http / https 链接")

    host = parts.hostname
    if not host:
        raise URLNotAllowedError("无效的链接")

    lowered = host.lower()
    if lowered in ("localhost",) or lowered.endswith(".local"):
        raise URLNotAllowedError("不允许访问本地地址")

    if _PRIVATE_RE.match(lowered) or lowered.startswith("["):
        try:
            if lowered.startswith("[") and lowered.endswith("]"):
                ipaddress.ip_address(lowered[1:-1])
            else:
                ipaddress.ip_address(lowered.split("%")[0])
            raise URLNotAllowedError("不允许访问内网或回环地址")
        except ValueError:
            pass

    try:
        addr = ipaddress.ip_address(lowered.split("%")[0])
        if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
            raise URLNotAllowedError("不允许访问内网或保留地址")
    except ValueError:
        pass

    if "169.254.169.254" in lowered or "metadata.google" in lowered:
        raise URLNotAllowedError("不允许访问该主机")

    if allowed_hosts is not None and allowed_hosts:
        if lowered not in allowed_hosts and not any(
            lowered == h or lowered.endswith("." + h) for h in allowed_hosts
        ):
            raise URLNotAllowedError("该域名不在允许列表中")

    parsed = urlparse(raw)
    if not parsed.netloc:
        raise URLNotAllowedError("无效的链接")

    return raw
