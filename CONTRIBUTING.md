# Contributing to thistlegate

Thank you for helping improve thistlegate. Contributions should keep the
project understandable, deterministic, and safe to use as an evidence gate.

## Ways to contribute

- Report reproducible bugs.
- Improve documentation and examples.
- Add tests for unsupported or incorrectly handled inputs.
- Implement features that are consistent with the project scope.
- Improve error messages, developer tooling, or CI.

Before beginning substantial work, open an issue so the change can be aligned
with maintainers before you invest time.

## Development setup

Requirements:

- Python 3.10 or newer
- `pip`

From the repository root:

```console
python -m pip install -e .
python -m unittest discover -s tests -v
```

The runtime package has no third-party dependencies. Test additions should
normally use Python's standard `unittest` module.

## Making a change

1. Fork the repository and create a focused branch.
2. Keep changes narrowly scoped.
3. Add or update tests for behavior that changes or is newly introduced.
4. Update relevant documentation and examples.
5. Run the full test suite.
6. Check the diff for credentials, build output, or local paths.
7. Open a pull request with a clear description and reproduction steps.

## Pull request expectations

A pull request should:

- explain the problem and proposed solution;
- include focused tests;
- avoid unrelated cleanup;
- preserve supported Python behavior;
- document behavior changes or new public APIs;
- pass all GitHub Actions checks;
- not weaken verification, receipt handling, or evidence isolation.

If a change affects security behavior or documented limitations, call it out
explicitly in the pull request.

## Testing

Run the complete suite:

```console
python -m unittest discover -s tests -v
```

Test names should describe externally observable behavior rather than
implementation details.

## Documentation

Update [README.md](README.md) when public behavior, installation, APIs,
security limitations, or troubleshooting instructions change.

Keep examples runnable. If an example requires a provider or network service,
clearly mark the provider-specific boundary and avoid embedding credentials.

## Security issues

Do not report vulnerabilities in a public issue. Follow [SECURITY.md](SECURITY.md).

## License

By contributing, you agree that your contributions will be licensed under the
repository's [MIT License](LICENSE).