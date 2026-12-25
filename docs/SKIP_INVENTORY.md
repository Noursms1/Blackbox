# Every skip, what it depends on, and whether it is a check where it runs

A skip that fires in the environment it runs in is a check that exists in the
name and not in the place that matters. This file lists every skip in `tests/`,
says what its condition depends on, whether that condition holds in CI, and
which of three things it is:

- **legitimate**: the condition is met in CI, so the tests run there. The skip
  only fires on a machine that lacks something the project already declares, and
  in CI its absence would be a broken install rather than a supported setup.
- **decorative**: the condition is absent in CI by construction, so the tests
  never run where it counts. It reports coverage it does not have.
- **belongs in another job**: the tests are real and the dependency is real, but
  no job installs it, so today it is decorative in practice and needs a job of
  its own.

`tests/test_v156_skip_inventory.py` reads this table and the source: a skip in
`tests/` that is not listed here fails the suite, and so does a row whose
classification is not one of the three words above.

## The inventory

| Site | Construct | Depends on | Met in CI | Classification |
| --- | --- | --- | --- | --- |
| `tests/adapters/test_java_adapter.py` | `pytest.mark.skipif` | `tree-sitter-java not available` | yes: `tree-sitter-java==0.23.5` is a declared dependency, installed by `pip install -e ".[dev,demo]"` | legitimate |
| `tests/test_v07_java_scan.py` | `pytest.mark.skipif` | `tree-sitter-java not available` | yes, same dependency | legitimate |
| `tests/test_v07_smoke.py` | `pytest.mark.skipif` | `tree-sitter-java not available` | yes, same dependency | legitimate |
| `tests/test_v113_phase0.py` | `pytest.importorskip` | `the CycloneDX validator is an extra` | yes: `cyclonedx-python-lib>=11` is in the `dev` extra, which the suite job installs | legitimate |
| `tests/test_v113_phase0.py` | `pytest.importorskip` | `the CycloneDX validator is an extra` | yes, same extra | legitimate |
| `tests/test_v115_mcp_client.py` | `pytest.importorskip` | `the official MCP client is a test extra` | no: `mcp>=2` is the `mcp` extra and the suite job installs `.[dev,demo]` | belongs in another job |
| `tests/test_input_contract_matrix.py` | `pytest.skip` | `root can read anything; run this case as a normal user` | yes: the suite job runs as a non-root user, so the test runs there | legitimate |
| `tests/test_version_consistency.py` | `pytest.skip` | `the distribution is not installed and this interpreter is below 3.11` - `pyproject.toml` requires 3.11 or later, so an older interpreter cannot install the project and has no metadata to compare the package version with | yes: CI and the product run 3.11 or later and install the project, so the assertion runs there; it skips only on an interpreter the project declares unsupported | legitimate |
| `tests/test_v162_grammar_pin.py` | `pytest.skip` | `the distribution is not installed and this interpreter is below 3.11` - the pin is checked against the installed distribution's RECORD, which needs the project installed, and `pyproject.toml` requires 3.11 or later | yes: CI runs 3.11 and later with the project installed, so the pin is checked there; it skips only on an interpreter the project declares unsupported | legitimate |

Four tests skip in the suite job today, and they are all the MCP client tests
behind the single `importorskip` above. That is the count CI prints as
`4 skipped`.

The `test_input_contract_matrix.py` skip guards the permission-denied case, which
cannot be exercised as root: root reads a mode-000 file, so the assertion would
fail for a reason that says nothing about the manifest. It is classified
legitimate because the condition it depends on holds in the suite job, which runs
as a normal user and therefore runs the test rather than skipping it. It fires
only for a developer running the suite as root locally, and it stays visible here
so that a root run reports a declared skip instead of a silent gap. It does not
change the count CI prints: four skips in the suite job, as above.

## What each classification means for the four skips

The MCP client tests are the only ones that skip in CI. They are real tests: they
start the export server and drive it with the official client. No job installs
`mcp`, so the check has never run where it counts. The fix is a job that installs
`.[mcp]` and runs that file, or the deletion of the tests if the client is not
worth a job. Both are the owner's call; until one happens the row stays
classified as it is rather than being called legitimate.

The tree-sitter-java and CycloneDX skips are legitimate and stay. Their
conditions are declared dependencies of the environments that run them, so the
skip can only fire where the install is broken, and a broken install is not a
supported configuration.

## Removed, not skipped

`tests/test_v06_sandbox.py` had a skip inside a test: the sandbox cleanup test
caught `NotImplementedError` and skipped, because the sandbox was not implemented
when the test was written. The sandbox is implemented, so the branch could only
fire if the feature regressed, and it would then have turned a regression into a
skip. The branch is gone and a `NotImplementedError` now fails that test.
