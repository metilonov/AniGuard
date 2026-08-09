from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit


def validate_public_https_url(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    raw = value.strip()
    parsed = urlsplit(raw)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Ссылка должна использовать HTTPS")
    if parsed.username or parsed.password:
        raise ValueError("Ссылка не должна содержать логин или пароль")
    if parsed.port not in {None, 443}:
        raise ValueError("Разрешён только стандартный HTTPS-порт")
    host = parsed.hostname.rstrip(".").casefold()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError("Локальные адреса запрещены")
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return raw
    if not ip.is_global:
        raise ValueError("Локальные и служебные IP-адреса запрещены")
    return raw
