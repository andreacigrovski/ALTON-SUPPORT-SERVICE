# ALTON Support Service – Reliability Report

## 1. Project Objective

The objective was to improve the performance, reliability,
and cost efficiency of the existing ALTON Energy Support
Service without compromising retrieval consistency.

## 2. Technical Implementation

### Asynchronous Processing

The ticket triage pipeline was converted to asynchronous
processing using async/await.

Blocking model provider calls are executed using
asyncio.to_thread(), allowing the event loop to remain
responsive while handling concurrent requests.

### Couchbase Embedding Cache

Help-centre corpus embeddings are stored in Couchbase
Capella with a 24-hour TTL.

The cache key includes the model provider, embedding model,
and corpus content hash.

Customer-specific query embeddings are calculated for each
request. Complete customer responses are not cached.

If Couchbase is unavailable, the application falls back
to calculating embeddings directly.

### Circuit Breaker

The account lookup service uses a circuit breaker with:

- Failure threshold: 5 failures
- Recovery timeout: 30 seconds
- Closed, open, and half-open states

This prevents repeated calls to a failing dependency.

### Automatic Retry

Temporary model failures are retried automatically.

- Maximum attempts: 3
- Exponential backoff: 1 and 2 seconds
- Permanent errors are not retried

### Graceful Degradation

When the help-centre retrieval service is unavailable,
the application preserves urgency classification and
account information.

It returns a predefined fallback message and an empty
sources list instead of generating an unsupported answer.

## 3. Performance Benchmark

Test conditions:

- Model provider: mock
- Requests: 100
- Concurrency: 5
- Random seed: 7
- Environment: local development
- Same sample ticket workload

| Metric | Before | After | Change |
|---|---:|---:|---:|
| Success rate | 100% | 100% | Unchanged |
| Wall time | 30.61 s | 24.19 s | -21.0% |
| Throughput | 3.27 req/s | 4.13 req/s | +26.3% |
| P50 latency | 1535 ms | 1162 ms | -24.3% |
| P95 latency | 1551 ms | 1202 ms | -22.5% |
| P99 latency | 1663 ms | 2247 ms | +35.1% |
| Estimated cost | EUR 0.5150 | EUR 0.4939 | -4.1% |

The benchmark demonstrated improved throughput and
lower median and P95 latency.

P99 latency increased. Initial cache population and
concurrent cache misses are possible contributing factors,
but their individual impact was not isolated.

These measurements were collected during development,
before the final reliability changes.

## 4. Cost and Quality Decision

Corpus embedding caching was selected because the
help-centre corpus remains unchanged between requests.

Reusing these embeddings avoids repeated model calls.

The estimated model cost decreased by 4.1%.

These are simulated costs from the mock provider,
not actual production API charges.

Quality was evaluated using three customer queries:

- Duplicate direct debit
- Contract cancellation
- Account access

All three produced identical retrieved documents,
ranking, and similarity scores with and without caching.

This demonstrates retrieval consistency for the tested
queries, but does not establish overall answer quality.

## 5. Controlled Failure Testing

### Retrieval Failure

Before the fix:

- HTTP 500 Internal Server Error
- Unhandled RetrievalUnavailable exception

After the fix:

- HTTP 200
- Urgency classification preserved
- Account information preserved
- Empty sources list
- Explicit fallback message
- Processing time: 321.60 ms

### Retry Testing

Three controlled scenarios passed:

- Recovery after a temporary failure
- Retry exhaustion after three attempts
- No retry for permanent failures

### Circuit Breaker Testing

Seven tests passed, covering normal operation,
failure thresholds, blocked requests, recovery,
account lookup integration, and concurrent requests.

## 6. Automated Test Results

Total tests: 21
Passed: 21
Failed: 0

One dependency deprecation warning remains.

The warning does not prevent successful test execution.

## 7. Decisions and Rejected Alternatives

Corpus embedding caching was preferred over complete
response caching because customer-specific responses
may contain changing account information.

Semantic response caching was not implemented because
similar requests may require different answers.

Unlimited retries were rejected because they could
increase latency, costs, and dependency overload.

A deterministic fallback was preferred over generating
an answer without supporting help-centre documents.

## 8. Known Limitations and Trade-offs

- Performance measurements use the mock provider.
- Real production API savings have not been measured.
- P99 latency requires further investigation.
- Concurrent cold-cache requests may duplicate work.
- Cache failures and misses are not fully distinguished.
- Quality testing covers only three retrieval queries.
- Retry exhaustion and other dependency failures may
  still require additional API-level error handling.
- Production-scale load testing has not been performed.

## 9. Reproducing the Results

Install dependencies:

    python -m pip install -r requirements.txt

Run automated tests:

    python -m pytest -v

Start the service without Couchbase configuration:

    MODEL_PROVIDER=mock COUCHBASE_CONNECTION_STRING="" python -m uvicorn app.main:app --port 8001

For the caching benchmark, configure Couchbase credentials
in a local .env file and start:

    MODEL_PROVIDER=mock python -m uvicorn app.main:app --port 8001 --env-file .env

Run the benchmark in a separate terminal:

    python scripts/load_probe.py --url http://127.0.0.1:8001/v1/triage --requests 100 --concurrency 5 --seed 7

Simulate retrieval failure:

    MODEL_PROVIDER=mock FAULT_RETRIEVAL_DOWN=true python -m uvicorn app.main:app --port 8001

Send a POST request to /v1/triage using Swagger UI.

Stop the running server before starting another instance.
Couchbase cache state may affect benchmark results.

## 10. Supporting Evidence

- evidence/baseline.txt
- evidence/after_cache.txt
- evidence/quality_check.txt
- evidence/failure_retrieval.txt
- evidence/final_tests.txt

## 11. Conclusion

The project demonstrates measurable performance
improvements, reduced estimated model costs,
controlled failure recovery, and retrieval consistency.

The implementation is suitable for an educational
demonstration. Additional production validation
is required before production deployment.
