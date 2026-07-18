import asyncio
import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from scraper.crawler import Crawler


RAW_CSV = Path(__file__).parent.parent / 'data' / 'raw' / 'sample-websites.csv'
OUTPUT_JSONL = Path(__file__).parent.parent / 'data' / 'processed' / 'scraped.jsonl'


async def main(limit: Optional[int] = None):
    domains = _load_domains()
    if limit:
        domains = domains[:limit]

    print(f'Crawling {len(domains)} domains...')
    crawler = Crawler(concurrency=60, timeout=12.0)

    start = time.time()
    results = []
    for i, domain in enumerate(domains, 1):
        result = await crawler.crawl_domain(domain)
        result.crawl_timestamp = datetime.now(timezone.utc).isoformat()
        results.append(result)
        if i % 100 == 0 or i == len(domains):
            elapsed = time.time() - start
            print(f'  [{i}/{len(domains)}] done in {elapsed:.1f}s — last status: {result.status}')

    OUTPUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSONL, 'w') as f:
        for r in results:
            f.write(json.dumps({
                'domain': r.domain,
                'status': r.status,
                'url': r.url,
                'phones': r.phones,
                'socials': r.socials,
                'address_raw': r.address_raw,
                'error_detail': r.error_detail,
                'contact_page_fetched': r.contact_page_fetched,
                'crawl_timestamp': r.crawl_timestamp,
            }) + '\n')

    elapsed = time.time() - start
    success = sum(1 for r in results if r.status == 'success')
    print(f'\nDone. {success}/{len(results)} successful in {elapsed:.1f}s')
    print(f'Output: {OUTPUT_JSONL}')


def _load_domains() -> list[str]:
    domains = []
    with open(RAW_CSV, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            domain = row.get('domain', '').strip().lower()
            if domain:
                domains.append(domain)
    return domains


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=None, help='Crawl only N domains (for testing)')
    args = parser.parse_args()
    asyncio.run(main(limit=args.limit))
