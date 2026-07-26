from __future__ import annotations

import logging

from elasticsearch import Elasticsearch
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

INDEX_NAME = "companies"


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=5),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def retrieve_candidates(
    es: Elasticsearch,
    domain: str | None = None,
    phone: str | None = None,
    facebook: str | None = None,
    name: str | None = None,
    size: int = 20,
) -> list[dict]:
    should_clauses = []

    if domain:
        should_clauses.append({"term": {"domain": domain}})

    if phone:
        should_clauses.append({"term": {"phones": phone}})

    if facebook:
        should_clauses.append({"term": {"socials.facebook_handle": facebook}})

    if name:
        should_clauses.append(
            {"match": {"name_variants": {"query": name, "fuzziness": "AUTO"}}}
        )
        should_clauses.append(
            {"match": {"name_blob_raw": {"query": name, "fuzziness": "AUTO"}}}
        )

    if not should_clauses:
        return []

    query = {
        "bool": {
            "should": should_clauses,
            "minimum_should_match": 1,
        }
    }

    response = es.search(
        index=INDEX_NAME,
        query=query,
        size=size,
    )

    hits = response["hits"]["hits"]
    results = []
    for hit in hits:
        doc = hit["_source"]
        doc["_es_score"] = hit["_score"]
        results.append(doc)

    logger.info("Retrieved %d candidates from ES", len(results))
    return results
