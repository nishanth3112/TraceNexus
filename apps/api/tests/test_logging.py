import logging

import trace_nexus.main  # noqa: F401  (configures logging on import)


def test_ingestion_logs_print_but_httpx_urls_do_not() -> None:
    # httpx logs every request URL at INFO, and Etherscan URLs carry the API key.
    assert logging.getLogger("trace_nexus.services.ingestion").getEffectiveLevel() <= logging.INFO
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
