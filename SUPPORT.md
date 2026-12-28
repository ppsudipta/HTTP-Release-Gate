# Getting help with HTTP Release Gate

Start with the [four-question FAQ](README.md#faq), the [sample workflow](examples/github-actions.yml) or the [usage guide](docs/usage.md).

## Troubleshoot a run

| Symptom | First check |
| --- | --- |
| Connection refused | Start the API before the gate. Verify that the process running the gate can reach the port on `127.0.0.1`. A container has its own loopback interface. |
| HTTP 200 but the gate blocks | Check the response type, required JSON fields and latency limit in the summary. |
| Missing latency measurements | Check readiness first. The gate skips sampling when readiness fails. |
| Green job with a blocked decision | Check [report-only mode and trial settings](docs/usage.md#report-only-mode). A successful job alone may hide a failed check. |
| CLI exits with code 2 | Check the configuration and report destination. See [exit codes](docs/usage.md#exit-codes-and-reports). |

## Ask a question or report a bug

[Search existing issues](https://github.com/ppsudipta/HTTP-Release-Gate/issues?q=is%3Aissue) first. If nothing matches, [open an issue](https://github.com/ppsudipta/HTTP-Release-Gate/issues/new/choose) with the following details.

- Version or commit, installation method, operating system and runner or Python version.
- Minimal command or workflow snippet using a local test service and fake data.
- Expected result, actual decision, exit code or step outcome, and relevant redacted output.

For feature requests, describe the release decision you need to make and why the current checks fall short. See [CONTRIBUTING.md](CONTRIBUTING.md) to propose a change.

## Security and privacy

Keep credentials, private URLs, real payloads and identifying logs out of public issues. For suspected vulnerabilities, follow the [private reporting instructions](SECURITY.md#report-privately).
