import re
import json
from typing import Optional
from selectolax.parser import HTMLParser
import phonenumbers
from phonenumbers import NumberParseException


BLOCKLIST_PATH_PREFIXES = {
    'sharer', 'share.php', 'sharer.php', 'intent/tweet', 'plugins',
    'pages/create', 'policy.php', 'privacy', 'tr', 'dialog/'
}

PHONE_REGEX = re.compile(
    r'(?:\+?1[-.\s]?)?'
    r'(?:\(?\d{3}\)?[-.\s]?)'
    r'\d{3}[-.\s]?\d{4}'
)

ADDRESS_REGEX = re.compile(
    r'([A-Z][A-Za-z\s\.\']+?),\s*'
    r'([A-Z]{2})\s+'
    r'(\d{5}(?:-\d{4})?)'
)


def extract_phones_from_tel_links(html: str) -> list[str]:
    tree = HTMLParser(html)
    phones = []
    for node in tree.css('a[href^="tel:"]'):
        href = node.attributes.get('href', '')
        raw = href.replace('tel:', '').strip()
        parsed = _parse_phone(raw)
        if parsed:
            phones.append(parsed)
    return list(dict.fromkeys(phones))


def extract_phones_from_text(html: str) -> list[str]:
    tree = HTMLParser(html)
    body_text = tree.body.text(separator=' ', strip=True) if tree.body else ''
    phones = []
    for match in PHONE_REGEX.finditer(body_text):
        raw = match.group(0)
        parsed = _parse_phone(raw)
        if parsed:
            phones.append(parsed)
    return list(dict.fromkeys(phones))


def _parse_phone(raw: str) -> Optional[str]:
    try:
        parsed = phonenumbers.parse(raw, "US")
    except NumberParseException:
        digits = re.sub(r'\D', '', raw)
        if len(digits) <= 10:
            candidate = digits
        else:
            candidate = '+' + digits
        try:
            parsed = phonenumbers.parse(candidate, "US")
        except NumberParseException:
            return None
    if phonenumbers.is_valid_number(parsed):
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    return None


def extract_social_links(html: str) -> dict[str, list[str]]:
    tree = HTMLParser(html)
    socials: dict[str, list[str]] = {
        'facebook': [],
        'instagram': [],
        'linkedin': [],
        'twitter': [],
        'youtube': [],
    }

    platform_patterns = {
        'facebook': re.compile(r'(?:https?://)?(?:www\.)?(?:facebook|fb)\.com/', re.IGNORECASE),
        'instagram': re.compile(r'(?:https?://)?(?:www\.)?instagram\.com/', re.IGNORECASE),
        'linkedin': re.compile(r'(?:https?://)?(?:www\.)?linkedin\.com/', re.IGNORECASE),
        'twitter': re.compile(r'(?:https?://)?(?:www\.)?(?:twitter|x)\.com/', re.IGNORECASE),
        'youtube': re.compile(r'(?:https?://)?(?:www\.)?youtube\.com/', re.IGNORECASE),
    }

    for node in tree.css('a[href]'):
        href = node.attributes.get('href', '').strip().lower()
        if not href.startswith(('http://', 'https://', '/')):
            continue

        if _is_blocklisted(href):
            continue

        for platform, pattern in platform_patterns.items():
            if pattern.search(href):
                if platform == 'linkedin' and '/company/' not in href and '/in/' not in href:
                    continue
                if platform == 'youtube' and ('/channel/' not in href and '/@' not in href and '/user/' not in href):
                    continue
                if href not in socials[platform]:
                    socials[platform].append(href)

    return socials


def _is_blocklisted(url: str) -> bool:
    for prefix in BLOCKLIST_PATH_PREFIXES:
        if f'/{prefix}' in url or url.endswith(f'/{prefix}'):
            return True
    return False


def extract_address(html: str) -> Optional[str]:
    address = _extract_address_jsonld(html)
    if address:
        return address

    address = _extract_address_tag(html)
    if address:
        return address

    address = _extract_address_regex(html)
    if address:
        return address

    return None


def _extract_address_jsonld(html: str) -> Optional[str]:
    tree = HTMLParser(html)
    for node in tree.css('script[type="application/ld+json"]'):
        try:
            data = json.loads(node.text())
            if isinstance(data, dict):
                addr = _find_postal_address(data)
                if addr:
                    return addr
            elif isinstance(data, list):
                for item in data:
                    addr = _find_postal_address(item)
                    if addr:
                        return addr
        except (json.JSONDecodeError, TypeError):
            continue
    return None


def _find_postal_address(data: dict) -> Optional[str]:
    if data.get('@type') == 'PostalAddress':
        parts = []
        for key in ('streetAddress', 'addressLocality', 'addressRegion', 'postalAddress'):
            val = data.get(key)
            if val:
                parts.append(str(val))
        if parts:
            return ', '.join(parts)
    for key, val in data.items():
        if isinstance(val, dict):
            result = _find_postal_address(val)
            if result:
                return result
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    result = _find_postal_address(item)
                    if result:
                        return result
    return None


def _extract_address_tag(html: str) -> Optional[str]:
    tree = HTMLParser(html)
    for node in tree.css('address'):
        text = node.text(strip=True)
        if text:
            return text
    return None


def _extract_address_regex(html: str) -> Optional[str]:
    tree = HTMLParser(html)
    footer = tree.css_first('footer')
    text = footer.text(separator=' ', strip=True) if footer else tree.body.text(separator=' ', strip=True) if tree.body else ''
    match = ADDRESS_REGEX.search(text)
    if match:
        return match.group(0)
    return None
