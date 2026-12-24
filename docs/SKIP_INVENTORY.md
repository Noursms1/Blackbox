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

Four tests skip in the suite job today, and they are all the MCP client tests
behind the single `importorskip` above. That is the count CI prints as
`4 skipped`.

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
