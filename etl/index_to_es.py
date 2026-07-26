import json
import logging
import time
from pathlib import Path

from dotenv import load_dotenv
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

BASE = Path(__file__).resolve().parent.parent
MERGED_FILE = BASE / "data" / "processed" / "merged.jsonl"
INDEX_NAME = "companies"

load_dotenv(BASE / ".env")

import os
ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")


INDEX_MAPPING = {
    "settings": {
        "analysis": {
            "normalizer": {
                "lowercase_normalizer": {
                    "type": "custom",
                    "filter": ["lowercase"],
                }
            }
        }
    },
    "mappings": {
        "properties": {
            "domain": {"type": "keyword", "normalizer": "lowercase_normalizer"},
            "commercial_name": {"type": "text"},
            "legal_name": {"type": "text"},
            "name_variants": {"type": "text"},
            "name_variants_normalized": {"type": "keyword", "normalizer": "lowercase_normalizer"},
            "name_blob_raw": {"type": "text"},
            "phones": {"type": "keyword"},
            "phones_raw": {"type": "text"},
            "socials": {
                "properties": {
                    "facebook_handle": {"type": "keyword", "normalizer": "lowercase_normalizer"},
                    "facebook_url": {"type": "keyword"},
                    "instagram_handle": {"type": "keyword", "normalizer": "lowercase_normalizer"},
                    "linkedin_handle": {"type": "keyword", "normalizer": "lowercase_normalizer"},
                    "twitter_handle": {"type": "keyword", "normalizer": "lowercase_normalizer"},
                }
            },
            "address_raw": {"type": "text"},
            "crawl_status": {"type": "keyword"},
            "crawl_timestamp": {"type": "date"},
        }
    },
}


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def wait_for_es(es):
    logger.info("Waiting for Elasticsearch at %s ...", ES_HOST)
    es.cluster.health(wait_for_status="yellow", request_timeout=5)
    logger.info("Elasticsearch is ready")


def create_index(es):
    if es.indices.exists(index=INDEX_NAME):
        logger.info("Deleting existing index '%s'", INDEX_NAME)
        es.indices.delete(index=INDEX_NAME)
    logger.info("Creating index '%s'", INDEX_NAME)
    es.indices.create(index=INDEX_NAME, body=INDEX_MAPPING)


def load_documents():
    docs = []
    with open(MERGED_FILE) as f:
        for line in f:
            line = line.strip()
            if line:
                docs.append(json.loads(line))
    return docs


def bulk_index(es, docs):
    actions = []
    for doc in docs:
        action = {
            "_index": INDEX_NAME,
            "_source": doc,
        }
        actions.append(action)

    success, errors = bulk(es, actions, raise_on_error=True)
    return success, errors


def main():
    es = Elasticsearch(ES_HOST)

    wait_for_es(es)

    create_index(es)

    logger.info("Loading documents from %s", MERGED_FILE)
    docs = load_documents()
    logger.info("Loaded %d documents", len(docs))

    start = time.time()
    success, errors = bulk_index(es, docs)
    elapsed = time.time() - start

    logger.info("Indexed %d documents in %.2fs", success, elapsed)

    es.indices.refresh(index=INDEX_NAME)

    count = es.count(index=INDEX_NAME)
    logger.info("Verified index count: %d", count["count"])

    if errors:
        logger.warning("Bulk errors: %s", errors)


if __name__ == "__main__":
    main()
