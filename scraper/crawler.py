import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx

from scraper.extractors import (
    extract_phones_from_tel_links,
    extract_phones_from_text,
    extract_social_links,
    extract_address,
)


CONTACT_PATHS = {'/contact', '/contact-us', '/about'}
PARKED_INDICATORS = [
    'domain for sale', 'buy this domain', 'this domain is for sale',
    'parked page', 'parked domain', 'domain may be for sale',
]
REALISTIC_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
}


@dataclass
class CrawlResult:
    domain: str
    status: str  # success, timeout, dns_error, http_error, blocked, parked
    url: Optional[str] = None
    html: Optional[str] = None
    phones: list[dict] = field(default_factory=list)
    socials: dict = field(default_factory=dict)
    address_raw: Optional[str] = None
    error_detail: Optional[str] = None
    contact_page_fetched: bool = False
    crawl_timestamp: Optional[str] = None


class Crawler:
    def __init__(self, concurrency: int = 60, timeout: float = 12.0):
        self.semaphore = asyncio.Semaphore(concurrency)
        self.timeout = httpx.Timeout(connect=8.0, read=timeout, write=timeout, pool=timeout)
        self.limits = httpx.Limits(max_connections=concurrency)

    async def crawl_domain(self, domain: str) -> CrawlResult:
        async with self.semaphore:
            result = CrawlResult(domain=domain, status='unknown')
            try:
                html = await self._fetch_with_fallback(domain, result)
                if html is None:
                    return result

                if self._is_parked(html):
                    result.status = 'parked'
                    result.html = html
                    return result

                result.html = html
                result.status = 'success'

                phones_tel = extract_phones_from_tel_links(html)
                phones_text = extract_phones_from_text(html)
                all_phones = list(dict.fromkeys(phones_tel + phones_text))
                result.phones = [
                    {'number': p, 'method': 'tel_link' if p in phones_tel else 'regex'}
                    for p in all_phones
                ]

                result.socials = extract_social_links(html)

                result.address_raw = extract_address(html)

                contact_url = self._find_contact_page(html, domain)
                if contact_url:
                    contact_html = await self._fetch_single(contact_url)
                    if contact_html:
                        result.contact_page_fetched = True
                        c_phones_tel = extract_phones_from_tel_links(contact_html)
                        c_phones_text = extract_phones_from_text(contact_html)
                        c_all = list(dict.fromkeys(c_phones_tel + c_phones_text))
                        existing_numbers = {p['number'] for p in result.phones}
                        for p in c_all:
                            if p not in existing_numbers:
                                result.phones.append({
                                    'number': p,
                                    'method': 'tel_link' if p in c_phones_tel else 'regex',
                                })

                        if not result.address_raw:
                            result.address_raw = extract_address(contact_html)

            except Exception as e:
                result.status = 'http_error'
                result.error_detail = str(e)

            return result

    async def _fetch_with_fallback(self, domain: str, result: CrawlResult) -> Optional[str]:
        last_error = None
        for scheme in ('https', 'http'):
            url = f'{scheme}://{domain}'
            html = await self._fetch_single(url)
            if html is not None:
                result.url = url
                return html
        result.status = 'http_error'
        result.error_detail = f'Failed to fetch {domain} via https or http'
        return None

    async def _fetch_single(self, url: str, retries: int = 1) -> Optional[str]:
        async with httpx.AsyncClient(
            timeout=self.timeout,
            limits=self.limits,
            headers=REALISTIC_HEADERS,
            follow_redirects=True,
            max_redirects=5,
            verify=False,
        ) as client:
            for attempt in range(retries + 1):
                try:
                    resp = await client.get(url)
                    if resp.status_code == 403:
                        if attempt < retries:
                            await asyncio.sleep(1)
                            continue
                        return None
                    if resp.status_code >= 400:
                        return None
                    return resp.text
                except httpx.ConnectTimeout:
                    return None
                except httpx.ReadTimeout:
                    return None
                except httpx.ConnectError:
                    if attempt < retries:
                        await asyncio.sleep(1)
                        continue
                    return None
                except Exception:
                    return None
        return None

    def _is_parked(self, html: str) -> bool:
        tree_text = html[:5000].lower()
        return any(indicator in tree_text for indicator in PARKED_INDICATORS)

    def _find_contact_page(self, html: str, domain: str) -> Optional[str]:
        from selectolax.parser import HTMLParser
        tree = HTMLParser(html)
        for node in tree.css('a[href]'):
            href = node.attributes.get('href', '').lower()
            parsed = urlparse(href)
            if parsed.path.rstrip('/') in CONTACT_PATHS:
                if parsed.netloc and parsed.netloc.lower() != domain.lower():
                    continue
                return urljoin(f'https://{domain}', href)
        return None
