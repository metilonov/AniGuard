from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit


URL_RE = re.compile(r"(?i)(?:https?://|www\.)[^\s<>]+|\b[a-z0-9а-яё.-]+\.(?:com|net|org|io|me|ru|by|рф|xyz|top|click|zip|mov|work|support|site|online|shop)(?:/[^\s<>]*)?")
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "cutt.ly", "clck.ru", "is.gd", "rb.gy"}
SUSPICIOUS_TLDS = {"zip", "mov", "top", "click", "work", "support", "xyz", "site", "online"}
BRAND_TOKENS = {"telegram", "ton", "binance", "google", "apple", "discord", "steam", "paypal", "vk"}
CYRILLIC_LOOKALIKES = set("аеорсхуктмв")
LATIN_LOOKALIKES = set("aeopcyxktmb")


@dataclass(slots=True)
class URLRisk:
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    redirect_chains: list[list[str]] = field(default_factory=list)


class URLSafetyService:
    def analyze(
        self,
        text: str,
        *,
        allowlist: set[str] | None = None,
        blocklist: set[str] | None = None,
    ) -> URLRisk:
        allowlist = {x.casefold().strip(".") for x in (allowlist or set())}
        blocklist = {x.casefold().strip(".") for x in (blocklist or set())}
        result = URLRisk()
        for raw in URL_RE.findall(text or ""):
            value = raw if "://" in raw else "https://" + raw
            try:
                parsed = urlsplit(value)
                host = (parsed.hostname or "").casefold().strip(".")
            except Exception:
                continue
            if not host:
                continue
            result.domains.append(host)
            if host in allowlist or any(host.endswith("." + item) for item in allowlist):
                continue
            if host in blocklist or any(host.endswith("." + item) for item in blocklist):
                result.score += 80
                result.reasons.append("домен находится в чёрном списке группы")
            try:
                ipaddress.ip_address(host)
                result.score += 28
                result.reasons.append("ссылка ведёт напрямую на IP-адрес")
            except ValueError:
                pass
            if parsed.username or parsed.password:
                result.score += 35
                result.reasons.append("в URL спрятаны учётные данные")
            if host.startswith("xn--") or ".xn--" in host:
                result.score += 18
                result.reasons.append("IDN/punycode-домен")
            labels = host.split(".")
            tld = labels[-1] if labels else ""
            if tld in SUSPICIOUS_TLDS:
                result.score += 18
                result.reasons.append(f"подозрительная зона .{tld}")
            if host in SHORTENERS:
                result.score += 14
                result.reasons.append("сокращатель скрывает конечный адрес")
            token = host.replace("-", "").replace(".", "")
            if any(ch in CYRILLIC_LOOKALIKES for ch in token) and any(ch in LATIN_LOOKALIKES for ch in token):
                result.score += 25
                result.reasons.append("смешение кириллицы и латиницы в домене")
            if any(brand in token for brand in BRAND_TOKENS) and not any(host.endswith(domain) for domain in ("telegram.org", "telegram.me", "t.me", "google.com", "apple.com", "discord.com", "steampowered.com", "paypal.com", "vk.com", "binance.com")):
                result.score += 22
                result.reasons.append("домен имитирует известный бренд")
            if len(host) > 45 or host.count("-") >= 4:
                result.score += 8
                result.reasons.append("аномально сложный домен")
        result.score = min(100.0, result.score)
        result.domains = sorted(set(result.domains))
        result.reasons = list(dict.fromkeys(result.reasons))
        return result


    @staticmethod
    async def _host_is_public(host: str) -> bool:
        host = (host or "").casefold().strip(".")
        if not host or host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
            return False
        try:
            address = ipaddress.ip_address(host)
            return bool(address.is_global)
        except ValueError:
            pass
        try:
            infos = await asyncio.wait_for(
                asyncio.to_thread(socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM),
                timeout=1.5,
            )
        except Exception:
            return False
        addresses = []
        for info in infos:
            try:
                addresses.append(ipaddress.ip_address(info[4][0]))
            except Exception:
                continue
        return bool(addresses) and all(address.is_global for address in addresses)

    async def _resolve_redirect_chain(self, raw_url: str, *, max_hops: int = 3) -> list[str]:
        value = raw_url if "://" in raw_url else "https://" + raw_url
        parsed = urlsplit(value)
        host = (parsed.hostname or "").casefold().strip(".")
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.username
            or parsed.password
            or parsed.port not in {None, 80, 443}
            or host not in SHORTENERS
            or not await self._host_is_public(host)
        ):
            return []
        try:
            import aiohttp
        except Exception:
            return []

        class PublicOnlyResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host: str, port: int = 0, family: int = socket.AF_UNSPEC):
                infos = await asyncio.wait_for(
                    asyncio.to_thread(
                        socket.getaddrinfo,
                        host,
                        port,
                        family=family,
                        type=socket.SOCK_STREAM,
                    ),
                    timeout=1.5,
                )
                result = []
                for fam, socktype, proto, _canon, sockaddr in infos:
                    address = ipaddress.ip_address(sockaddr[0])
                    if not address.is_global:
                        raise OSError("AniGuard заблокировал приватный адрес")
                    result.append(
                        {
                            "hostname": host,
                            "host": str(address),
                            "port": port,
                            "family": fam,
                            "proto": proto,
                            "flags": socket.AI_NUMERICHOST,
                        }
                    )
                if not result:
                    raise OSError("DNS не вернул публичный адрес")
                return result

            async def close(self) -> None:
                return None

        chain = [value]
        timeout = aiohttp.ClientTimeout(total=3.0, connect=1.5, sock_read=1.5)
        headers = {"User-Agent": "AniGuard-LinkSafety/6.2.0"}
        connector = aiohttp.TCPConnector(
            resolver=PublicOnlyResolver(),
            use_dns_cache=False,
            limit=4,
        )
        try:
            async with aiohttp.ClientSession(
                timeout=timeout,
                headers=headers,
                connector=connector,
            ) as client:
                current = value
                for _ in range(max(1, min(max_hops, 5))):
                    current_parsed = urlsplit(current)
                    current_host = (current_parsed.hostname or "").casefold().strip(".")
                    if (
                        current_parsed.scheme not in {"http", "https"}
                        or current_parsed.username
                        or current_parsed.password
                        or current_parsed.port not in {None, 80, 443}
                        or not await self._host_is_public(current_host)
                    ):
                        break
                    async with client.get(current, allow_redirects=False) as response:
                        if response.status not in {301, 302, 303, 307, 308}:
                            break
                        location = response.headers.get("Location")
                        if not location:
                            break
                        target = urljoin(current, location)
                        target_parsed = urlsplit(target)
                        target_host = (target_parsed.hostname or "").casefold().strip(".")
                        if (
                            target_parsed.scheme not in {"http", "https"}
                            or target_parsed.username
                            or target_parsed.password
                            or target_parsed.port not in {None, 80, 443}
                            or not await self._host_is_public(target_host)
                        ):
                            break
                        chain.append(target)
                        current = target
        except Exception:
            return chain if len(chain) > 1 else []
        return chain if len(chain) > 1 else []

    async def analyze_async(
        self,
        text: str,
        *,
        allowlist: set[str] | None = None,
        blocklist: set[str] | None = None,
        resolve_redirects: bool = False,
    ) -> URLRisk:
        result = self.analyze(text, allowlist=allowlist, blocklist=blocklist)
        if not resolve_redirects:
            return result
        for raw in URL_RE.findall(text or "")[:4]:
            host = (urlsplit(raw if "://" in raw else "https://" + raw).hostname or "").casefold()
            if host not in SHORTENERS:
                continue
            chain = await self._resolve_redirect_chain(raw)
            if not chain:
                continue
            result.redirect_chains.append(chain)
            final = chain[-1]
            extra = self.analyze(final, allowlist=allowlist, blocklist=blocklist)
            result.score += extra.score
            result.domains.extend(extra.domains)
            result.reasons.extend(extra.reasons)
            result.reasons.append(f"раскрыт редирект: {host} → {(urlsplit(final).hostname or final)[:120]}")
        result.score = min(100.0, result.score)
        result.domains = sorted(set(result.domains))
        result.reasons = list(dict.fromkeys(result.reasons))
        return result


url_safety_service = URLSafetyService()
