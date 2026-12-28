# Performance engineering

HTTP Release Gate is designed to minimize the cost of obtaining a dependable release decision. Speed and low resource use are objectives, while correctness, privacy and predictable behavior remain requirements.

## What to measure

| Area | Measurement |
| --- | --- |
| Cold CLI startup | Wall-clock time from invocation to a local, no-network command completing (for example `--version`). |
| Policy validation | End-to-end time to validate representative one-route and 20-endpoint policies offline, including startup. |
| Request execution | Wall time, attempts completed, concurrency bound and measured latency on a controlled loopback fixture. |
| Report generation | Time and output size for text, versioned JSON and HTML reports from identical measurements. |
| Resource use | Peak resident memory, CPU time and published artifact sizes. |

Initial engineering goals are low startup overhead, fast offline validation, bounded concurrency with no unintended requests or retries, and efficient report serialization. A sub-100 ms cold CLI startup and validation of a small policy are aspirational reference-runner targets, not measured results or universal guarantees. Establish a baseline before enforcing numerical speed budgets.

## Reproducibility

- Record the exact commit, Python version, operating system, CPU, memory and environment.
- Use the same synthetic loopback fixture, request counts, configured concurrency, response size and policy on both revisions.
- Run repeated trials with warm-up separated from measurement; publish the sample count, median and tail latency.
- Measure process-level time separately from API response latency. Use no-network commands for isolated CLI and validation measurements.
- Include both healthy and blocked cases. Verify request counts and decisions, not only speed. Run workloads within supported limits.
- Store sanitized aggregate measurements only; never include credentials, real payloads or internal hostnames.

## Optimization and regression review

Profile before changing the implementation. Prefer improvements that preserve existing behavior and avoid new runtime dependencies. Evaluate connection reuse, bounded parallelism, serialization and parsing changes with deterministic functional tests as well as performance measurements.

Use a dedicated, clearly described benchmark environment where feasible. Hosted CI timings may vary, so calibrate regression thresholds against a recorded baseline and investigate noisy results rather than treating a single slow run as definitive.

Publish actual measured results with their method and scope. Compare equivalent workloads and disclose important differences; avoid claiming a universal speedup or naming a fastest tool without supporting data.

See the [roadmap](../ROADMAP.md) for the broader v2.0 engineering direction.
