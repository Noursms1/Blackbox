# The export layer

Phase 0 of the roadmap: a versioned export of what the engine found, a read-only
MCP surface over it, and an SBOM from the dependency inventory.

The rule this layer answers to: **it sits above the engine and never changes it.**
Nothing here analyses a file, re-scores a finding or invents an edge. Every value
is either copied from the report the engine wrote or a hash of one, so any export
can be checked against its report.

## 1. Versioned JSON export

`blackbox export json --report report.json --out export.json`

Schema `blackbox.export/v1`, version `1.0.0`, shipped as
`blackbox/schema/export-v1.json` (JSON Schema draft 2020-12). The document:

| Field | What it holds |
| --- | --- |
| `schema`, `schema_version` | the identity of this contract |
| `generator` | product and version that produced the report |
| `run` | input label, export time, `report_sha256`, engine commit |
| `claim_vocabulary` | the four claim words and what each one means |
| `summary` | counts of what this document holds |
| `findings` | one row per finding, with a content-addressed id |
| `evidence` | one row per place a risk cites, with the excerpt and its hash |
| `call_graph` | the dependency graph's nodes and edges (the import layer; see the note below) |
| `risks` | the register, with the finding ids that feed each risk |
| `provenance` | where this came from and how it was produced |

### What `call_graph` holds here

The export's `call_graph` field restates the import layer, exactly as it always
has, and the schema is unchanged by the call layer the report gained in 0.8.5.
The two are not the same thing and this document should not pretend they are: a
consumer that wants caller-to-callee edges reads `call_graph` in `report.json` or
the `call_graph.json` artefact. Repointing this field would change what an
existing field means without changing its name, so it needs a schema version of
its own rather than a quiet edit.

### Stable ids

`finding_id` is `BF-` plus a hash of the finding's file, line, title and the hash
of its evidence excerpt. It is derived from content, not from position, so two
exports of the same results give the same ids and adding a finding does not
renumber the rest. Two genuinely identical findings keep distinct ids (`-2`,
`-3`), so nothing collapses.

`engine_id` keeps the engine's own `F-0001` so the export and the report can be
joined in both directions.

### Validation

`validate_export(document)` checks a document against the shipped schema and
returns the list of problems. `write_export` refuses to write a document that
fails it. The validator covers the subset of JSON Schema the export uses (type,
required, const, enum, items, properties, additionalProperties).

## 2. Read-only MCP

`blackbox export mcp --export export.json`

JSON-RPC 2.0 over stdio, one message per line. Eight tools, all reads:

`list_findings`, `get_finding`, `list_evidence`, `get_evidence`,
`get_call_graph`, `get_summary`, `get_schema`, `validate`.

There is no write tool, no command tool and no external tool. The module opens
its file read-only; a test asserts that no write-mode open, `write_text`,
`unlink`, `os.remove` or `subprocess` appears in it, and that calling every tool
leaves the export's bytes unchanged.

The surface is also driven by the **official MCP Python SDK client** over stdio
(`tests/test_v115_mcp_client.py`): handshake, `list_tools`, `call_tool` for the
summary, a listing and a validation, and a write-named tool rejected with
`MCPError`. That test is skipped when the `mcp` extra is absent.

The protocol is tested through a **real process**: `blackbox export mcp` is
spawned, the messages are written to its stdin and its stdout is read back, so
the test covers the transport and not just the handler. It drives `initialize`,
the `initialized` notification (which must produce no reply), `tools/list`, a
`tools/call` for a listing, a lookup and a validation, an unknown tool and an
unknown method, and checks the export's hash is unchanged afterwards.

## 3. SBOM

`blackbox export sbom --report report.json --out sbom.json --created-at <iso>`

CycloneDX 1.5. Components are the files the dependency inventory names, each with
its role and language as properties; relations are the inventory's own edges. No
package, version or licence is invented: the engine does not resolve packages, so
none is reported, and the document says so in `metadata.properties`.

Every document is checked against the **published CycloneDX schema**, offline,
by the CycloneDX project's own validator (`cyclonedx-python-lib`, the `sbom`
extra). `write_sbom` refuses to write a document that fails, and a test feeds
the validator a deliberately broken component to prove the check is real and
not a rubber stamp.

### Two modes

`--mode compact` (the default) keeps the export small: a finding carries
`contexts_ref` and the counts, and one resolver reads the contexts from the
report's occurrence table. `--mode self-contained` embeds the table and each
finding's contexts, so the document can be read without the report. Both modes
describe the same findings, and a test resolves both and asserts they are
equal, finding by finding.

## What this layer deliberately does not do

- It does not re-run, re-score or re-order anything. `tests/test_v113_phase0.py`
  asserts the report is byte-identical after an export, a SBOM and an MCP call.
- It does not add findings. The export's finding count equals the report's.
- It does not claim the export is a complete inventory of a system's packages.

## 4. Version 2: the provenance block

Schema `blackbox.export/v2`, version `2.0.0`, shipped as
`blackbox/schema/export-v2.json`. v2 adds two required fields and changes what
one of them holds:

| Field | What it holds |
| --- | --- |
| `provenance` | the report's provenance block: `scheme`, the four `states` and their meanings, `document` (the origin object v1 carried at the top level) and `entries` (one per measurement) |
| `measurements` | one row per number the report prints: `key`, `provenance_id`, `numerator`, `denominator`, `unit` |
| `capability_measurements` | the same rows for the numbers the engine carries about itself |

`docs/REPORT_PROVENANCE.md` states the contract those fields carry.

### Which version a document is

The exporter follows the report, it does not assign a version retroactively:

- a report that carries a provenance block is exported under **v2**;
- a report from an engine that predates the block is exported under **v1**,
  unchanged, and its numbers state no provenance because it has none.

`read_export(document)` says which version it read, in `schema_read_as`. A v1
document is read as v1 and its `provenance` object is kept under
`provenance.document`; the block it returns is empty, because a reader that
invented entries for it would be inventing provenance. A document that names no
schema is read as v1 and says so.

### What v2 refuses to write

`write_export` refuses a document whose numbers do not resolve: every row must
name an entry the block holds, an unverified entry may not carry a numerator, and
every row must carry its unit. The engine's own report is the source, and this
layer still re-scores nothing.
