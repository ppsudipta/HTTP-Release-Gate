# HTTP Release Gate reference

Use the installed `http-release-gate` command, `python3 release-check.pyz` or `python3 -m http_release_gate` from the repository root. Existing `release-check` commands and the source launcher `python3 release_check.py` still work. Check [SHA256SUMS](https://github.com/ppsudipta/HTTP-Release-Gate/releases/download/v1.0.0/SHA256SUMS) alongside the downloads.

## Generate a policy

Run `http-release-gate init` in a terminal for guided setup. For noninteractive setup, supply the options directly.

```sh
http-release-gate init --port 8001 --ready /health --route /products --require-key products --max-p95-ms 300 --github-actions
http-release-gate --validate-config gate.yml
```

Setup creates `gate.yml` in the current directory. The optional health route is a separate suite check. Each API route starts with five attempts and requires 100% success. Review these defaults against a known-good build. Use `--output my-policy.yml` to write a different file without generating a workflow. Existing files are preserved.

With `--github-actions`, the generated `.github/workflows/http-release-gate.yml` validates the policy on pull requests and manual runs. Add a trusted `.github/scripts/start-api.sh` that starts the test service in the background and waits for readiness. Once present, the workflow also runs the gate in warning mode. Review the script and thresholds before enabling enforcement.

To import [an OpenAPI 3.x document](../examples/openapi.yml), use a fresh output path.

```sh
http-release-gate init --from-openapi examples/openapi.yml --port 18887 --output imported.yml
http-release-gate --validate-config imported.yml
```

The importer accepts a local JSON or YAML file up to 1 MiB. It selects up to 20 literal GET routes with explicit 2xx codes and skips paths that need credentials, parameters, request bodies or unresolved operation references. It checks the JSON content type when every selected success response declares only `application/json`. It ignores server URLs, never fetches references and does not execute requests. Review routes, limits and base paths manually. YAML aliases, anchors and explicit tags are unsupported.

For a larger shared specification, select public GET operations by exact, case-sensitive tag before applying the 20-route limit:

```sh
http-release-gate init --from-openapi api.yml --include-tag catalog --port 8001 --output catalog.yml
http-release-gate --validate-config catalog.yml
```

Untagged and nonmatching operations are skipped. The importer still rejects protected and otherwise ineligible routes. An empty tag, no eligible matching routes or more than 20 eligible matches is an error; existing files remain unchanged. `--include-tag` requires `--from-openapi`.

Validation uses the same parser as `--config`. It exits 0 for valid policies or 2 for invalid input and writes no reports. For a pre-commit check, run `http-release-gate --validate-config gate.yml` before starting the application. To automate this for a root-level `gate.yml`, see the [optional pre-commit example](../examples/pre-commit/).

## Requests

The CLI and [GitHub Action](../action.yml) target 127.0.0.1 only. For the inputs in this table, use `--` before CLI options. The Action uses fixed environment names for authorization and JSON.

| Input | Default | Behavior |
| --- | --- | --- |
| `port` | Required | Candidate port from 1 to 65535 |
| `route` | Off | Sample just this path. The report shows readiness as skipped. |
| `ready`, `work` | `/ready`, `/work` | Without `route`, check readiness once before sampling a different path. |
| `require-key` | Off | Require this top-level or dot-separated nested key in a JSON object. |
| `expect-type` | Off | Require the selected field to have the given JSON type, regardless of its value. |
| `min-items`, `max-items` | Off | Require the `require-key` JSON array to have at least / at most N items (whole numbers, 0 or more). |
| `expect-content-type` | Off | Match the media type case-insensitively, ignoring parameters such as charset. |
| `require-header` | Off | Require one response header name, case-insensitively. Values are never reported. |
| `max-p95-increase-ms` | Off | Allow at most this many extra milliseconds over the live baseline. |
| `expect-status` | `200` | Comma-separated expected HTTP status codes (100–599). |
| `ready-retries` | `0` | Retry readiness up to 30 times in two-route mode. Omit retries with `route` or `config`. |
| `ready-retry-delay-ms` | `250` | Wait 50–5000 ms between readiness attempts. |
| `keep-alive` | Off | Reuse one TCP/TLS connection across sequential work samples. |
| `samples` | 20 GET/HEAD, 1 POST | Send 1–100 requests in total. |
| `concurrency` | 1 | Use 1–8 workers. Multiple workers need a single GET route. |
| `min-pct` | 95 | Require 1–100 percent success, in whole numbers. |
| `max-p95-ms` | Off | Positive whole milliseconds. |
| `max-p99-ms` | Off | Maximum p99 in whole milliseconds for a single check. |
| `max-error-pct` | Off | Use 0–99.99 percent in place of `min-pct` for a single check. |
| `https`, `ca-file` | Off, system trust | Enable verified TLS. Optionally provide a PEM CA bundle. |
| `method` | GET | HEAD checks status and headers without reading a response body. POST requires a JSON body. |
| `baseline-port`, `max-drop-pp` | Off, 0 | Compare with another port and allow a drop in percentage points. |

Use an ASCII path beginning with a single slash. URL-encode spaces and non-ASCII characters. Query strings are sent as written. Quote paths in the shell. Keep secrets out of URLs because command arguments, workflow files and server logs can expose them.

### Authorization and HTTPS

Set a CI secret to the complete Authorization header value, including its scheme. For the CLI, supply the variable name using `--auth-env API_AUTH`. For GitHub Actions, use `auth: 'true'`. A missing or empty variable stops the check before any request. Use only trusted code and an isolated test service with a limited test credential. Never send secrets to a contributor's unreviewed build.

```yaml
- uses: ppsudipta/HTTP-Release-Gate@v1.0.0
  env:
    HTTP_RELEASE_GATE_AUTHORIZATION: ${{ secrets.TEST_API_AUTH }}
  with:
    port: '8443'
    route: '/api/products?limit=5'
    require-key: products
    auth: 'true'
    https: 'true'
    ca-file: test-ca.pem
```

The certificate must cover IP address 127.0.0.1. Use a trusted CA file on the runner or omit `ca-file` for system trust. Verification errors block the check. The gate never follows redirects. Readiness is always a GET without credentials. Use `route` if only the protected endpoint is available.

### JSON POST

Only use a repeatable, side-effect-free endpoint such as a price preview. Set `HTTP_RELEASE_GATE_JSON` in the Action step environment and `method: POST` under `with`. The CLI lets you choose a variable name. The request has content type `application/json` and a 64 KiB body limit. POST sends one request unless you explicitly raise `samples`. One sample cannot estimate a latency distribution. Both POST and authorization are disabled for baseline comparisons and built-in scenarios.

```sh
export PREVIEW='{"quantity":2}'
http-release-gate --port 8443 --https --ca-file test-ca.pem \
  --route /price/preview --method POST --json-env PREVIEW \
  --auth-env API_AUTH --require-key total
```

## How the gate works

```sh
http-release-gate --port 8001 --ready /health --work /api/products \
  --require-key products --samples 50 --min-pct 98 --max-p95-ms 350 \
  --html build-42.html --format text
```

At least 49 of 50 requests must succeed and the 48th fastest request must complete within 350 ms. Measure a known-good build under comparable conditions before choosing limits.

1. When enabled, readiness requires HTTP 200. A failure skips work for that build.
2. Count each failed work request. An unexpected status (HTTP 200 is the default), transport failure, truncated or oversized bodies and failed JSON checks count as errors. Successful bodies must fit within 1 MiB, or 64 KiB with JSON validation.
3. Compare the exact success count against the configured minimum. Equality passes.
4. Measure every work attempt from connection setup through completion, including failures. For an expected status this includes reading the body and any JSON validation. With the default connection settings, unexpected responses stop at the headers. Exclude readiness. Sort durations and take rank `ceil(0.95 × count)`. Below 20 samples this is the maximum. Compare before rounding. Equality passes.

The default timeout is two seconds per blocking socket operation. Set a separate total job deadline. A small sequential sample can catch a regression but cannot establish long-term availability. See the [worked latency budget guide](latency-budget.md) for the effect of sample size and the limit boundary.

## Exit codes and reports

| Exit | Meaning | Next step |
| --- | --- | --- |
| 0 | All limits passed or a block was advisory | Read the decision before promoting |
| 1 | A check blocked the build | Hold promotion and inspect the explanation |
| 2 | Invalid configuration or report write failure | Correct the job and rerun |

The CLI prints text in a terminal and JSON when piped. Select `--format text`, `--format json`, `--format markdown` or [Prometheus](prometheus.md). Markdown prints a GitHub-flavored summary table for CI pull request comments, for one check or a `--config` suite. JSON includes ordered durations and one-based failure positions. Use `--html` with a new filename to create a standalone report. Reports omit URLs, authorization values and request and response bodies.

GitHub Actions writes a job summary and exposes `decision`, `enforced`, `success-pct`, `error-pct`, `p95-ms` and `p99-ms`. Numeric outputs are empty when readiness fails. The p99 output is also empty unless a p99 limit was set. By default a block fails the step.

## Report-only mode

Try a new policy on pull requests before making it a deployment requirement. Compare the same login page with and without enforcement.

```sh
python3 -m http_release_gate --demo login --report-only --format text  # warns, exits 0
python3 -m http_release_gate --demo login --format text                # blocks, exits 1
```

For GitHub Actions, start your test API on the runner first. Use a route where the test data should include at least one product.

```yaml
- name: Preview the product check
  id: products
  uses: ppsudipta/HTTP-Release-Gate@v1.0.0
  with:
    port: '8001'
    route: '/products'
    require-key: products
    min-items: '1'
    max-p95-ms: '250'
    enforce: 'false'
```

If every request returns `{"products":[]}`, the step succeeds with a warning. The summary shows **WOULD BLOCK** and explains that 20 of 20 requests returned an array of length 0. The outputs remain `decision=block` and `enforced=false`. Remove `enforce: 'false'` to start blocking the step.

Advisory mode also works with YAML suites and comparisons. JSON keeps the original decision and adds `"enforced": false`. JUnit failures and Prometheus measurements still reflect the check. A separate JUnit consumer may fail its own step. Invalid configuration and report write errors still exit 2. A readiness failure is a block, so it warns in advisory mode. Keep enforcement enabled on a deployment gate that relies on the step's exit code.

### Trial with GitHub Actions continue-on-error

Prefer `enforce: 'false'` for policy tuning. Use step-level `continue-on-error: true` only in a trial job that cannot deploy, when you want to observe the normal enforcing step without stopping the job. GitHub also tolerates other step failures here, including invalid settings.

After starting the sample API on the runner, add these steps under `jobs.<job_id>.steps`:

```yaml
- name: Trial the products gate
  id: trial
  continue-on-error: true
  uses: ppsudipta/HTTP-Release-Gate@v1.0.0
  with:
    port: '8001'
    route: '/products.json'
    require-key: products
    max-p95-ms: '250'

- name: Inspect the original result
  if: ${{ !cancelled() }}
  run: echo "Gate outcome = ${{ steps.trial.outcome }}"
```

A failed step can have `outcome=failure` and `conclusion=success` after GitHub applies [continue-on-error](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#steps-context). Check the job summary and logs to distinguish a blocked check from a setup error. For a required gate, remove `continue-on-error`, leave enforcement on and make deployment depend on the check job succeeding.

## Compare your builds

Start a known-good build on port 8000 and a candidate on port 8001. Use the same safe, repeatable read-only routes on each. Here the products endpoint should return an object such as `{"products":[]}`.

```sh
http-release-gate --baseline-port 8000 --port 8001 \
  --ready /health --work /api/products --require-key products \
  --samples 20 --min-pct 95 --max-p95-ms 350 --max-drop-pp 0 --html compare-42.html
```

Both builds must pass the absolute check. The candidate must also stay within the allowed drop in **percentage points**. A drop from 100% to 95% fails at the default of 0 and passes at 5. Counts are compared before rounding. An unhealthy baseline blocks promotion. Both services are sampled in sequence, so changing conditions can influence the result. A small sample can catch a fault but cannot prove a statistically significant regression.

For a single service, leave out `--baseline-port` and `--max-drop-pp`. Write JSON for your pipeline with `--format json`. Reports include one-based request numbers and failure types without saving URLs, credentials or response bodies.

Set `--max-p95-increase-ms 50` alongside `--baseline-port` to catch regressions even when both builds meet the absolute limit. With a 100 ms baseline, 150 ms passes and 151 ms blocks. A zero allowance permits equal or faster results. A failed readiness probe still blocks the comparison.

## Compare saved reports

Save a single check from each build. Use the same endpoint, configuration and test environment for both.

```sh
http-release-gate --port 8000 --route /products --format json-v1 > baseline.json
http-release-gate --port 8001 --route /products --format json-v1 > candidate.json
http-release-gate compare baseline.json candidate.json --max-drop-pp 0 --max-p95-increase-ms 50
```

In CI, download the previous successful build's trusted baseline artifact, save the candidate report and run the third command offline. Preserve a failed candidate's original status when archiving reports. A positive success delta means better results. A positive p95 delta means slower responses. The default allows zero success-rate drop and leaves latency increase uncapped. Add `--format json` for a machine-readable comparison or `--report-only` for a warning.

Each input must be a single `json-v1` report up to 64 KiB with measured samples. A blocked baseline or candidate blocks comparison. Missing timings, skipped work, invalid inputs, and unequal sample counts, threshold settings or transport settings return 2. Reports cannot establish target identity, credentials, equivalent assertions, host load or artifact authenticity.

### Save the Action's measurements

The `json-report` Action input (CLI: `--json-report FILE`) writes the same versioned summary as
`--format json-v1` without measuring again or changing the usual output and job summary.
It records passing checks, blocks and advisory blocks, including suites and live comparisons.
Existing files are never overwritten; a write failure exits 2 even in advisory mode.
Invalid configuration produces no report.

For a runner with a local test API, check out a reviewed revision containing this feature
and prepare an evidence directory before running the Action:

```yaml
- run: mkdir -p evidence
- uses: ./
  with:
    port: '8001'
    route: /products
    json-report: evidence/candidate.json
- uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7
  if: always()
  with:
    name: candidate
    path: evidence/candidate.json
    if-no-files-found: warn
```

When the configuration is invalid, the upload warns about the missing file; the failed gate
step remains failed. Suppose a separate baseline job in the same workflow uploaded
a trusted single-check report as artifact `baseline`, named `gate.json`.
In a later job that depends on both measurement jobs, with the CLI already installed:

```yaml
- uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8
  with:
    name: baseline
    path: baseline
- uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8
  with:
    name: candidate
    path: candidate
- run: http-release-gate compare baseline/gate.json candidate/candidate.json
```

Only single-check artifacts containing measurements can be compared. A missing
artifact or report is not a passing comparison. No additional permissions are
granted by the Action.

### Compatibility

The [v1 JSON Schema](report-v1.schema.json) covers `--format json-v1` for single, comparison and suite runs. The checks array follows policy order, or baseline then candidate for comparisons. Times are milliseconds, percentages range from 0 to 100 and absent measurements are null. See [passing, blocked and skipped examples](../examples/reports). The default JSON output is separate and unchanged by this opt-in format.

Within 1.x, existing documented flags, exit codes, Action inputs and the v1 report's required fields retain their meaning. Consumers should ignore additive fields and reject unknown schema versions. Breaking changes to the report contract require a new schema version.

## Docker

Use [ppsudipta/http-release-gate:1.0.0](https://hub.docker.com/r/ppsudipta/http-release-gate) or build locally. See the [Compose walkthrough](../examples/compose/README.md) for isolated pass and block checks.

```sh
docker build -t http-release-gate:local .
docker run --rm --network container:my-test-app http-release-gate:local --port 8001 \
  --ready /health --work /api/products --require-key products --max-p95-ms 350
```

Use the running application container’s name and internal port. The checker shares its network namespace. Starting the image without a target exits 2.

## Check multiple endpoints

Use a single YAML file for up to 20 GET routes on one loopback port. The [sample policy](../examples/gate.yml) checks products and the API version. From a checkout, start `python3 tools/ci_service.py` in one terminal. Run these commands in a second terminal.

```sh
pipx install http-release-gate
http-release-gate --config examples/gate.yml --format text --junit gate.xml
```

The CLI installation and Docker image include PyYAML. For the standalone archive, source checkout or Action, install `python3 -m pip install "PyYAML>=6.0.2,<7"` into the same Python environment for YAML support. Single checks still work with just the standard library.

```yaml
port: 18887
timeout-ms: 2000
endpoints:
  - route: /work
    require-key: products
    samples: 5
    min-pct: 100
    max-p95-ms: 500
  - route: /version
    require-key: version
    expect-json: '2'
    samples: 2
```

Every route is checked in order, even after a block. Each must meet its own thresholds. The output uses endpoint numbers in file order to avoid disclosing URLs or expected values. A failed policy exits 1. Invalid configuration exits 2 before sending traffic. Files must fit in 64 KiB. Duplicate keys, anchors, aliases, explicit tags and unknown options are rejected.

The top-level port and endpoints are required. Each endpoint needs a route. Optional `expect-content-type`, `require-header`, `name` (non-sensitive label for reports) and `expect-status` (integer or list of status codes) are supported per endpoint. Defaults are 20 samples and 95% minimum success. Endpoint timeout overrides the file timeout. The optional p95 budget ranges from 1 to 3600000 ms. Suite mode supports `--https`, `--ca-file`, `--keep-alive`, `--html`, text, JSON, Markdown and JUnit. Use single-check mode for authenticated calls, POST, comparisons, readiness, and Prometheus.

### Values, timeouts and JUnit

```sh
http-release-gate --port 18887 --route /version --require-key version \
  --expect-json 2 --timeout-ms 1500 --junit version.xml
```

Use a JSON scalar after `--expect-json`. The value and type must match. A missing key returns `missing_key`, and a different value returns `value_mismatch`. In YAML put the JSON literal inside a string, such as `'true'`, `'null'`, `'2'` or `'"ready"'`. Use only non-sensitive test assertions. A bare NaN or infinity in a checked JSON response is invalid.

When a value changes between requests, check its type instead of its exact value:

```sh
http-release-gate --port 8001 --route /order --require-key order.id --expect-type integer
```

For a local fixture returning `{"order":{"id":42}}`, this passes. Returning `{"order":{"id":"42"}}` instead blocks with `type_mismatch`; an absent field reports `missing_key`. Neither outcome reports the value. The same `require-key` and `expect-type` keys work on a YAML endpoint or as Action inputs. Quote the type name `'null'` in YAML.

- `string` includes numeric strings; `boolean` accepts only true or false; `null` means a present JSON null.
- `integer` accepts JSON integer literals such as `0` or `-4`; `number` accepts integers and floating-point numbers. Neither accepts booleans.
- `object` and `array` accept their respective containers, even when empty.

You can combine a matching scalar type with `expect-json`, or `array` with item bounds. Incompatible combinations are configuration errors before any request.

To catch a list that suddenly comes back empty (or far too large), add `--min-items` and/or `--max-items` with `--require-key` pointing at the array:

```sh
http-release-gate --port 8001 --route /api/products --require-key products \
  --min-items 1 --max-items 100
```

Both bounds are optional and inclusive. Use whole numbers of 0 or more. In a YAML policy use the `min-items` and `max-items` keys on an endpoint with `require-key`. Avoid combining bounds with the scalar assertion `expect-json`. An array outside the bounds fails with `items_out_of_range`. Other types fail with `not_an_array`. For out-of-range requests the report includes the configured bounds and the smallest and largest failed lengths. Array contents stay out of reports.

### Response shape drift

Record the JSON field names and types (never response values) from a known-good build, then block a candidate if a field is removed or changes type. New fields are allowed.

```sh
http-release-gate --port 8001 --route /api/products --samples 1 --save-shape shape.json
http-release-gate --port 8001 --route /api/products --check-shape shape.json --ignore-field items[].debug_note
```

Review `shape.json` before committing it, because field names themselves (such as dynamic IDs used as object keys) can be sensitive.

The socket timeout is 1–60000 milliseconds per blocking operation, including readiness, with a default of 2000. A timeout counts as a transport error. Set a separate CI job deadline. JUnit writes one test case per check and refuses to overwrite a file. Archive the XML even on failure.

### GitHub Actions with YAML

```yaml
- run: python3 -m pip install "PyYAML>=6.0.2,<7"
- uses: ppsudipta/HTTP-Release-Gate@v1.0.0
  with:
    config: examples/gate.yml
    junit: gate.xml
- uses: actions/upload-artifact@v7
  if: always()
  with:
    name: junit
    path: gate.xml
```

Start your app and check out the policy first. In suite mode the Action exports the overall `decision` and writes a per-route table to the job summary. It also exports `enforced`. Single checks also support `expect-json`, `timeout-ms` and `junit` inputs. The project's [own CI workflow](../.github/workflows/release-reliability-tests.yml) posts one updated comment on same-repository PRs in a separate job without a checkout. Forks receive job summaries only. Using the Action alone does not grant write permissions or post comments.

## Bounded concurrency and error budgets

From the repository root, run a repeatable local GET against a test service you control.

```sh
python3 -m http_release_gate --port 8001 --route /products --require-key products \
  --samples 100 --concurrency 4 --max-error-pct 1 --max-p95-ms 250 --max-p99-ms 500 --format text
```

Four workers share **100 total attempts**. Each attempt uses a fresh connection. The timer starts in the worker, so queue time is excluded. Results and one-based failure positions follow submission order. Keep the default of one worker to measure sequential behavior.

- Choose 1–8 workers, at most the sample count. Multiple workers require a single GET route on 127.0.0.1. Omit keep-alive, baseline comparison and shape files. The gate never retries failed work. Interrupting cancels queued work and waits for active requests to finish. Keep a separate CI job timeout.
- Use `--max-error-pct` instead of `--min-pct`. Acceptable limits span 0 to 99.99 with up to two decimal places. The gate compares exact counts before display rounding. At 1%, one failure in 100 passes but one in 20 blocks.
- `--max-p99-ms` accepts 1–3600000 whole milliseconds. Rank is `ceil(0.99 × N)` across all work attempts, including failures. Below 100 samples p99 is the slowest request. Equality passes. Every configured limit must pass.
- Both new limits apply to single checks only. The Action accepts `concurrency`, `max-error-pct` and `max-p99-ms` as direct inputs. YAML suites do not support these three settings.

This short check can reveal errors that appear when requests overlap. Capacity planning still calls for a sustained load test.
