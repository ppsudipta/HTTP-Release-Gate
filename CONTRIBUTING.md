# Contributing

HTTP Release Gate is a lightweight, predictable release validation tool that runs locally with Python 3.10+ and no required cloud accounts. YAML configuration uses PyYAML. Read the [Road to v2.0](ROADMAP.md) for engineering priorities and the [performance engineering approach](docs/performance.md) for benchmark contributions.

1. Check open issues and pull requests. For a large change, discuss the use case before coding.
2. Fork the repository and create a short branch based on main.
3. Reproduce the issue with a local fixture, make a focused change, and add a regression test.
4. Run the checks below. Explain the behaviour before and after, the commands run and any checks you could not run.

```sh
python3 -m pip install "PyYAML>=6.0.2,<7"
python3 -m unittest discover -s tests -v
python3 -m http_release_gate.lab --scenario regression
python3 -m http_release_gate.lab --scenario healthy
python3 -m http_release_gate --demo healthy --format json
```

Also run `python3 -m http_release_gate --demo regression --format json` separately. Expect exit 1 and three HTTP 503s. The Kubernetes wrapper tests use a fake kubectl on POSIX platforms. No cluster is needed.

Use synthetic data and loopback servers. Never include credentials, real customer data, internal hostnames or production logs. Keep the lab's expected-rollback exit behaviour separate from the CI gate. Document CLI changes in [the reference](docs/usage.md).

A useful first contribution is a focused test for an uncovered HTTP edge case. Check the [issue list](https://github.com/ppsudipta/HTTP-Release-Gate/issues) for suggestions.

## Where to make a change

The runtime lives in `http_release_gate/`. Start with `cli.py` for decisions, `request.py` for input validation and `report.py` for the HTML report. The composite Action passes inputs through `tools/action_gate.py`. Examples and local HTTP fixtures live in `examples/` and `tests/`.

To record the optional lab walkthrough, install Playwright, Chromium and ffmpeg and run `python3 -m tools.record_walkthrough` from the repository root.

If you find the project useful, you can [star it on GitHub](https://github.com/ppsudipta/HTTP-Release-Gate). Stars are optional and never affect how we review contributions.
