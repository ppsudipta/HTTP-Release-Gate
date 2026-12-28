# HTTP Release Gate

**Stop a release when your API returns the wrong data or responds too slowly.** Run a check on your CI runner before deployment. Get a pass or block decision, the error rate and p95 latency.

[![Sponsor this project](https://raw.githubusercontent.com/ppsudipta/HTTP-Release-Gate/main/docs/sponsor.svg)](https://github.com/sponsors/ppsudipta)

![Both checks returned HTTP 200 on all 20 requests. The first passed at 0.54 ms p95 and the second exceeded the 250 ms limit at 400.64 ms.](https://raw.githubusercontent.com/ppsudipta/HTTP-Release-Gate/main/docs/latency.png)

[View the comparison](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/latency.png) · [Watch the original CI walkthrough](https://github.com/ppsudipta/HTTP-Release-Gate/releases/download/v0.7.0/latency.gif)

[FAQ and k6 comparison](#faq) · [Support](SUPPORT.md)

## GitHub Actions

Start your API on the same Linux runner with Python 3.10+ and Bash. A port and one route are enough.

```yaml
- uses: ppsudipta/HTTP-Release-Gate@v1.0.0
  with:
    port: '8001'
    route: '/products.json?limit=5'
```

By default, at least 19 of 20 requests must return HTTP 200 with a complete, bounded response. Add `require-key: products` to catch an HTML login page and `max-p95-ms: '250'` to catch the slowdown shown above. A block fails the step. Make deployment depend on success.

Set `enforce: 'false'` to try a policy in warning mode. A failed check reports **WOULD BLOCK** and keeps `decision=block`. Invalid settings still fail the step. For a temporary trial in a job that cannot deploy, see [step-level `continue-on-error`](docs/usage.md#trial-with-github-actions-continue-on-error).

**[Copy a complete workflow](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/examples/github-actions.yml)** into `.github/workflows/api-check.yml`. It starts a sample JSON service and checks it. Run it from Actions or open a pull request.

## Try it locally

Install [HTTP Release Gate from PyPI](https://pypi.org/project/http-release-gate/) with [pipx](https://pipx.pypa.io/) and Python 3.10 or newer. These two checks start their own local service.

```sh
pipx install http-release-gate
http-release-gate --demo healthy --format text
http-release-gate --demo login --format text --html login.html
```

The first check passes. The second blocks an HTTP 200 login page and exits with code 1 because the API promised JSON. Open `login.html` to inspect the failed requests. Use a fresh filename each time.

To check your own service on 127.0.0.1, change the port, route and expected JSON key.

```sh
http-release-gate --port 8001 --route '/products?limit=5' --require-key products
```

## Generate a policy

Run `http-release-gate init` for guided setup, or use these commands in a project with an OpenAPI file.

```sh
http-release-gate init --from-openapi openapi.json --port 8001
http-release-gate --validate-config gate.yml
```

Review the generated GET routes before starting your local test API. The first two commands send no traffic. When the API is ready, run `http-release-gate --config gate.yml --report-only --format text`.

For a products endpoint that should always return at least one item, check the media type, JSON structure and array length together.

```sh
http-release-gate --port 8001 --route /products --expect-content-type application/json \
  --require-key data.products --min-items 1
```

## Catch a response change

To catch response drift without writing per-field assertions, record the field names and types from your main branch and check pull requests against that file:

```sh
http-release-gate --port 8001 --route /api/products --samples 1 --save-shape shape.json
http-release-gate --port 8001 --route /api/products --check-shape shape.json
```

For a CI job summary, use `--format markdown`. To check status without reading a response body, use `--method HEAD`.

See the [full CLI & YAML reference](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md) for `--expect-status`, `--keep-alive`, `--ignore-field`, YAML suites, and HTML/JUnit reports.

For a standalone download, get [release-check.pyz](https://github.com/ppsudipta/HTTP-Release-Gate/releases/download/v1.0.0/release-check.pyz) and run `python3 release-check.pyz --demo healthy`. The [GitHub release](https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v1.0.0) includes the wheel and checksums.

## Choose your next check

- [Check multiple endpoints with YAML, assert JSON values and export JUnit](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md#check-multiple-endpoints) · [Starter config](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/examples/starter-gate.yml)
- [Troubleshooting (PATH, pipx, connection errors, protected `/ready`)](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/troubleshooting.md)
- [Catch a FastAPI login page that returns HTTP 200](https://github.com/ppsudipta/HTTP-Release-Gate/tree/main/examples/fastapi)
- [Check a Laravel API](https://github.com/ppsudipta/HTTP-Release-Gate/tree/main/examples/laravel)
- [Use a private API, verified HTTPS or a JSON POST](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md#requests)
- [Set limits, read exit codes or compare two builds](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md)
- [Calculate a p95 latency budget with synthetic samples](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/latency-budget.md)
- [Reproduce a slow HTTP 200 with Node.js](https://github.com/ppsudipta/HTTP-Release-Gate/tree/main/examples/node)
- [Check a Kubernetes pod or use GitLab and Jenkins](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/examples/README.md) · [Docker](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md#docker) · [Prometheus and Grafana](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/prometheus.md)
- [Generate a policy or GitHub Actions workflow](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md#generate-a-policy)
- [Compare saved reports offline](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md#compare-saved-reports)
- [Run the Docker Compose example](https://github.com/ppsudipta/HTTP-Release-Gate/tree/main/examples/compose) · [Docker Hub image](https://hub.docker.com/r/ppsudipta/http-release-gate)
- [Check concurrent requests, p99 and error budgets](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/docs/usage.md#bounded-concurrency-and-error-budgets)

## FAQ

### What does HTTP Release Gate do?

It sends a small set of HTTP requests to a local service and returns `pass` or `block` against your rules. For example, a checkout API can return HTTP 200 with a login page. Requiring an `order_id` JSON field catches that mistake.

### When should I use it?

Run it in CI after starting your application and before deploying it. Use it to catch changes in response data, error rate or latency. Start in [report-only mode](docs/usage.md#report-only-mode) while you tune the limits.

### What are its limits?

It targets `127.0.0.1` and samples up to 100 requests per check. Concurrency is limited to eight workers on a single GET route. A passing sample cannot establish production capacity. Your pipeline handles deployment and rollback.

### How is it different from k6?

Both tools can fail CI on a latency threshold. Use HTTP Release Gate for a focused question like “Does this build return the expected JSON within our p95 limit?” Use [k6 scenarios](https://grafana.com/docs/k6/latest/using-k6/scenarios/) and [thresholds](https://grafana.com/docs/k6/latest/using-k6/thresholds/) to ask “Does it still meet that limit as traffic increases?” You can run the gate on each pull request and k6 before a major release.

[Get help or report a problem](SUPPORT.md)

## Project direction

Our goal is to make release validation fast, secure, predictable and easy to integrate into CI/CD, with measurable performance and minimal operational overhead. Explore the [Road to v2.0](ROADMAP.md) and [performance engineering principles](docs/performance.md). Feedback and focused contributions are welcome.

## Contribute

[Pick a first issue](https://github.com/ppsudipta/HTTP-Release-Gate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) or [help with an integration](https://github.com/ppsudipta/HTTP-Release-Gate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22). Comment on the issue before starting. The [contributing guide](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/CONTRIBUTING.md) shows how to run the tests locally.

If HTTP Release Gate helped you catch a regression, you can [star the project](https://github.com/ppsudipta/HTTP-Release-Gate) or [sponsor its maintenance](https://github.com/sponsors/ppsudipta).

[![CI](https://github.com/ppsudipta/HTTP-Release-Gate/actions/workflows/release-reliability-tests.yml/badge.svg?branch=main)](https://github.com/ppsudipta/HTTP-Release-Gate/actions/workflows/release-reliability-tests.yml) · [GitHub Marketplace](https://github.com/marketplace/actions/http-release-gate-by-sudipta) · [MIT license](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/LICENSE)
