# Gate 4 discovery: eleven slices, and whether a parse path exists

This is a discovery pass, not an implementation and not a capability claim. It
answers one question for each of the eleven slices the owner registered on
2026-12-25: is there a parse path today, which grammar, at what version, under
what licence, what would it take, and what in that slice a parse tree cannot
give at all.

No row in `docs/CAPABILITY-BASELINE.md` changes because of this document. A
slice becomes a claim only when its own row is edited with a measurement and a
test, the way C# did on its branch.

## The rule this pass applies

A slice can take the parse path when four things hold, and the order below is
the order those four produce, not the order of the market or of familiarity:

1. **A grammar exists** that parses the slice's real source, not a subset of it.
2. **Its licence permits it here.** The product is `LicenseRef-Proprietary`
   (`pyproject.toml:11`), closed and distributed. A permissive licence (MIT, BSD,
   Apache-2.0) is usable. A copyleft grammar whose compiled parser ships inside
   the product carries an obligation the owner has to choose knowingly, so it is
   recorded as blocked, not adopted quietly.
3. **It installs on the product's platform.** The product's own instructions are
   Windows (`README.md`, Installation). A grammar with a `win_amd64` wheel costs
   nothing to add; a grammar with no package costs a build step on every
   developer machine and on the customer's.
4. **It parses a real tree at a measured rate.** Every number below names the
   tree and the commit it was read at, because a parse rate without a tree is a
   number about nothing.

The tiers that follow from those four:

| Tier | Meaning | Slices |
| --- | --- | --- |
| 1 | grammar installed, licence clean, measured high on a real tree | C#, PL/SQL, T-SQL |
| 2 | a path exists with a liability: no package, a young grammar, or a named construct gap | VB6, VB.NET, COBOL |
| 3 | no parse path today: a licence block, no grammar, or not a language | Database Analysis, Delphi, Oracle Forms |
| 4 | integration slices that cannot start until both sides land | C#/.NET to T-SQL, Forms to PL/SQL |

## The order, and what each step buys

| # | Slice | Path today | Measured | Verdict |
| --- | --- | --- | --- | --- |
| 1 | G4-001 C# / .NET | `tree-sitter-c-sharp` 0.25.1, MIT, wheel | 951/951 files clean | landed; the parse path is proven |
| 2 | G4-006 Oracle PL/SQL | `tree-sitter-plsql` 0.1.0, MIT, wheel | 111/114 package files clean | landed at `1ee43fe`; the call layer is measured on two trees |
| 3 | G4-002 T-SQL | `sqlglot` 30.41.0, MIT, pure Python | 392/433 and 125/129 statements | build on sqlglot, not on a tree-sitter grammar |
| 4 | G4-004 VB6 | `tree-sitter-vb6` (source only), MIT | 220/257 files clean | build, with a provenance decision |
| 5 | G4-003 VB.NET | `tree-sitter-vb-dotnet` 0.3.0, MIT, wheel | 91/145 files clean | build, and first add the `.vb` label |
| 6 | G4-008 COBOL | `tree-sitter-cobol` (source only), MIT | 9/106 files clean, EXEC blocks named | build, with an EXEC pre-pass |
| 7 | G4-009 Database Analysis | none, not a language | nothing measured | design the input contract first |
| 8 | G4-007 Delphi / Object Pascal | `tree-sitter-pascal` 0.11.0, **AGPL-3.0** | 169/257 files clean | blocked by licence; keep the regex layer |
| 9 | G4-005 Oracle Forms | none | nothing measurable | no parse path; needs an export |
| 10 | G4-010 C#/.NET to T-SQL | none | none | blocked behind 1 and 3 |
| 11 | G4-011 Forms to PL/SQL | none | none | blocked behind 9 |

The single most useful result of the pass: the two slices that look most like
"legacy" to a reader, Delphi and Oracle Forms, are the two that cannot start,
and the slice that can start cheapest after C# is PL/SQL, which is a database
language and not a program.

---

## G4-001 C# / .NET

**In the tree today.** `.cs` is detected as `C#` (`blackbox/detector.py:38`),
symbols are read by a pattern table (`blackbox/symbols.py:22`) and `using`
directives by a second one (`blackbox/dependencies.py:30`). The call layer
names six languages, C# among them (`blackbox/callgraph.py:32`), reads it with
`blackbox/callgraph_csharp.py` through the grammar declared at
`pyproject.toml:23`, and the slice carries an exit proof at
`docs/EXIT-PROOF-CSHARP.md`. It is one of two slices of the eleven that are
measured end to end, and it landed on `master` at `e2cc640`; PL/SQL followed it
and is measured on two trees of its own.

**The grammar.** `tree-sitter-c-sharp` 0.25.1, MIT, from
`tree-sitter/tree-sitter-c-sharp` (created 2016-11-15, 328 stars, pushed
2026-12-25). PyPI publishes a `cp310-abi3-win_amd64` wheel, and the parser loads
under the runtime the product already pins, `tree-sitter==0.26.1`
(`pyproject.toml:16`), at ABI 15. Licence read from the repository's licence
field and from the package's MIT classifier.

**Measured.** JamesNK/Newtonsoft.Json at `52fa3ae`: 951 `.cs` files, 1,394,614
nodes, 0 error nodes, 951 files clean. The call layer's own figures on the same
tree are 12,959 of 47,904 call sites resolved (27.05%), and 4,750 of 34,562
(13.74%) on App-vNext/Polly at `2f2627d` (`docs/EXIT-PROOF-CSHARP.md`).

**What it would take.** Nothing for the parse path. What remains is the .NET
project layer: `.csproj` and `.sln` are XML and are not read by a C# parse tree,
NuGet resolution needs a restore, and generated code (`*.Designer.cs`, Razor,
source generators) is not in the tree at all.

**What a parse tree cannot give.** MSBuild evaluation and its conditionals,
target and property inheritance, the NuGet graph, dispatch through DI
containers or reflection, `dynamic`, and any call the compiler would resolve
that the tree does not. A parse is not a compile; the exit proof says the same.

**Verdict.** Path exists and is measured. First in the order.

## G4-006 Oracle PL/SQL

**In the tree today.** `.pkb`, `.pks` and `.pls` are detected
(`blackbox/detector.py:32`), symbols come from a pattern table
(`blackbox/symbols.py:50`), and `FROM`/`JOIN` plus `EXECUTE IMMEDIATE` are read
as dependencies, the second one tagged `dynamic-sql`
(`blackbox/dependencies.py:67`).

**The grammar.** `tree-sitter-plsql` 0.1.0, MIT, from `njank/tree-sitter-plsql`
(created 2026-07-14, 4 stars, published 2026-12-16). A `cp310-abi3-win_amd64`
wheel exists. A second grammar, `andreasmaierde/tree-sitter-plsql` (MIT, 13
stars), was last pushed 2023-02-17 and publishes no package. ANTLR's
`grammars-v4` carries `sql/plsql` under a repository-level MIT licence, but that
route needs a generated parser and the ANTLR runtime, which is a second parser
model in the product.

**Measured.** mortenbra/alexandria-plsql-utils at `ada4875`: 114 package files
(`.pkb`, `.pks`), 310,686 nodes, 121 error nodes, 111 files clean (97.4%). The
three that carry errors are `pdfgen_pkg.pkb`, `ms_ews_util_pkg.pkb` and
`ooxml_util_pkg.pkb`. The same grammar on the same repository's 46 `.sql`
scripts: 17 clean (37.0%), because a SQL*Plus script is not a PL/SQL unit.

**What it would take.** An adapter, a resolver with its own refusal reasons, and
a decision about the grammar's youth: version 0.1.0, five months old, four
stars. Pinning it and owning the fork is the honest version of "we depend on
it". A pre-pass is needed for `.sql` scripts, which are SQL*Plus input rather
than PL/SQL source.

**What a parse tree cannot give.** What `EXECUTE IMMEDIATE` will run, database
links, grants and the security context a package runs under, package state,
conditional compilation (`$IF`), `DBMS_*` semantics, and the dependency edges
that only the data dictionary holds.

**Verdict.** Landed at `1ee43fe`, with an exit proof at `docs/EXIT-PROOF-PLSQL.md`:
the parse path and the call layer are measured on alexandria-plsql-utils at
`ada4875` (111 of 114 package files parse, 1,368 of 7,188 call sites resolve)
and on utPLSQL at `11b81f1` (164 of 190 parse, 2,650 of 6,727 resolve). The
provenance is still the weakest of any grammar worth using: version 0.1.0, one
release, and a fork of an earlier grammar whose copyright it carries.

## G4-002 T-SQL

**In the tree today.** `.sql` is detected as `SQL`
(`blackbox/detector.py:34`), with `FROM`/`JOIN`/`UPDATE`/`INTO` and `EXEC`
patterns (`blackbox/dependencies.py:72`). T-SQL is not a label: a batch, a `GO`
separator, a `[bracketed]` identifier and a stored procedure are all invisible
to a line pattern.

**The grammars, and what each measured.**

| Candidate | Licence | Package | Measured on AdventureWorks | Result |
| --- | --- | --- | --- | --- |
| `Crary-Systems/tree-sitter-tsql` | BSD-2-Clause | none, builds with gcc | 24,351 nodes, 10,784 error nodes | 44.3% of the tree is an error; unusable |
| `DerekStride/tree-sitter-sql` 0.3.13 | MIT | wheel | 43,058 nodes, 358 error nodes | 0.8% error density, 0 of 2 files clean |
| `sqlglot` 30.41.0 | MIT | pure-Python wheel | 392 of 433 batches, 125 of 129 | 90.5% and 96.9% of statements parse |

Trees: microsoft/sql-server-samples at `7f0630c`, `instawdb.sql` (433 batches)
and `instawdbdw.sql` (129 batches). The batches sqlglot rejects are the
statements it does not model (`PRINT`, some `CONVERT` forms), and it reports
them by name rather than silently mis-parsing them.

**What it would take.** A `GO` batch splitter, an adapter over sqlglot's AST,
and a decision that this slice's parser is not a tree-sitter grammar. sqlglot is
a mature, widely used library (9,904 stars, MIT, released weekly), which is the
opposite of the PL/SQL situation: the risk here is the parser model, not the
maintenance.

**What a parse tree cannot give.** Dynamic SQL, execution plans and actual row
counts, permissions and the security context, linked servers, cross-database
objects, and the order a deployment script has to run in. sqlglot's AST also
carries no per-node source positions, so line-level evidence would have to come
from its tokenizer; that was not verified here.

**Verdict.** Path exists through sqlglot. The tree-sitter options available
today do not parse T-SQL well enough to use.

## G4-004 VB6

**In the tree today.** The strongest coverage of any slice in tier 2 or below:
`.bas`, `.cls`, `.frm`, `.ctl` and `.vbp` are detected
(`blackbox/detector.py:10`), and `blackbox/vb6.py` reads procedures, project
items, `Declare` statements, `Object=` and `Reference=` lines with regular
expressions. That is level 1 and part of level 5 of the owner's eight levels,
and it is a pattern, not a tree.

**The grammar.** `Comet0322/tree-sitter-vb6`, MIT, created 2026-06-04, 0 stars,
pushed 2026-07-21. No PyPI package; the repository carries a `pyproject.toml`,
and `pip install ./tree-sitter-vb6` builds and imports. Two other repositories
with the same name carry no licence at all (`joannefan`, `andersonm3ai`) and are
unusable for that reason.

**Measured.** tannerhelland/PhotoDemon at `f46e2ad`, `Modules` and `Classes`:
257 files, 2,108,327 nodes, 346 error nodes, 220 files clean (85.6%). The
repository's own fixtures parse clean: `Main.frm` (95 nodes), `InvoiceForm.frm`
(144), `InvoiceEngine.bas` (161).

**What it would take.** A build step or a vendored wheel, and a provenance
decision: a grammar maintained by one anonymous repository with no releases is
a dependency the product would have to fork and own. Then the adapter and
resolver work, which is the same week every language costs
(`docs/LANGUAGE_COVERAGE.md`, "What each costs").

**What a parse tree cannot give.** `.frx` binary resource blocks, the compiled
form layout, `.vbp` build order and COM reference resolution, COM registration,
late binding through `Variant` and `Object`, and P-code versus native build
differences.

**Verdict.** Path exists, no package, and the liability is the grammar's
provenance rather than its parse rate.

## G4-003 VB.NET

**In the tree today.** Nothing. `.vb` is not in the detector at all; only
`.vbproj` is, as a project file (`blackbox/detector.py:40`). A VB.NET source
file in a customer tree is counted as unknown today, which is the lowest state
of any slice in this pass and is worth its own line in the inventory.

**The grammar.** `tree-sitter-vb-dotnet` 0.3.0, MIT, from
`repowise-dev/tree-sitter-vb-dotnet` (created 2026-09-04, 1 star). A second PyPI
name, `tree-sitter-vbnet` 0.1.0, points at `rrangraj/tree-sitter-vb-dotnet`,
which carries no licence file: two publishers, one grammar name, one of them
unlicensed. The wheel set has `win_amd64` and Linux x86_64 but no macOS x86_64.

**Measured.** staxrip/staxrip at `2283bfd`: 145 `.vb` files, 1,167,696 nodes,
801 error nodes, 91 files clean (62.8%).

**What it would take.** A `.vb` label in the detector, an adapter, and a fallback
for the third of files the grammar does not parse. The grammar is three months
old and has one star; the same pin-and-own decision as VB6, with a weaker
measured rate.

**What a parse tree cannot give.** `Option Strict Off` late binding, the `My`
namespace, designer-generated files, project references through MSBuild,
partial classes split across generated files, and default property semantics.

**Verdict.** Path exists and is young. Worth building after VB6, whose grammar
measures better, or first if the customer's estate is .NET rather than COM.

## G4-008 COBOL

**In the tree today.** `.cob`, `.cbl` and `.cpy` are detected
(`blackbox/detector.py:18`), with `COPY` and `CALL` patterns
(`blackbox/dependencies.py:60`). `COPY ... REPLACING` is read as a name, not
expanded, so a copybook's effect on the program is invisible.

**The grammar.** `yutaro-sakamoto/tree-sitter-cobol`, MIT, created 2022-09-10,
40 stars, pushed 2026-10-29. Its README states what it is: a COBOL85 grammar
based on opensource-cobol and tested against the NIST COBOL85 suite, which is
the strongest maturity evidence of any grammar in this pass. There is no PyPI
package and no `pyproject.toml`; it builds from `src/parser.c` and
`src/scanner.c` with a C compiler, and the symbol is `tree_sitter_COBOL`.

**Measured.** aws-samples/aws-mainframe-modernization-carddemo at `59cc6c2`:
106 files, 70,675 nodes, 116 error nodes, but only 9 files clean (8.5%). The
density is low and the coverage is patchy, which points at one construct rather
than at the grammar being wrong. It is: `CBPAUP0C.cbl` carries a single error
node spanning lines 219 to 386, and the cause is `EXEC DLI ... END-EXEC` at line
222. `EXEC CICS` and `EXEC SQL` are the same shape. A COBOL85 grammar has no
reason to parse them, and enterprise COBOL is full of them.

**What it would take.** A build step, then a pre-pass that lifts `EXEC` blocks
out of the source before parsing and hands their SQL to the SQL or PL/SQL
grammar. That pre-pass is the real work, and it is also the only honest way to
reach levels 3 and 4 on an enterprise COBOL estate.

**What a parse tree cannot give.** `COPY ... REPLACING` expansion (the tree sees
the program before the copybook is applied), `EXEC` block semantics, JCL step
order and dataset names, `COMP-3` and `REDEFINES` layout, `ALTER`/`GO TO` flow,
and the CICS transaction context.

**Verdict.** Path exists with a named gap. The gap is a design task, not a
grammar problem.

## G4-009 Database Analysis

**This is not a language, and no grammar can exist for it.** The slice is
whatever a customer's database is: DDL scripts, a `.dbf` file, a `.mdb`, or a
live catalog. Each has a different input path.

**What exists.** `.dbf` is detected as discovery-only
(`blackbox/detector.py:17`, `BINARY_EXTENSIONS` at line 78). `dbfread` 2.0.7
(MIT) reads DBF. `sqlglot` parses DDL, and was measured on the T-SQL trees
above. Catalog access needs a driver and a connection, which is a different
product surface from reading a tree on disk.

**Measured.** Nothing. This slice has no input defined yet, so there is nothing
to measure.

**What it would take.** An input contract before code: which of DDL export,
catalog dump, or `.dbf` the product accepts, and what it claims for each. The
owner's levels 1 and 2 apply to a file; a database has no files to count.

**What cannot be derived from any parse.** Row counts, data distribution,
index selectivity and whether an index is used, constraints enforced by
triggers or application code rather than DDL, privileges, sequences, and
statistics. All of it needs the database, not a tree.

**Verdict.** No parse path applies. This is a scope decision for the owner, not
an engineering estimate.

## G4-007 Delphi / Object Pascal

**In the tree today.** `.pas`, `.dpr` and `.dfm` are detected
(`blackbox/detector.py:7`), `uses` clauses are read as dependencies
(`blackbox/dependencies.py:48`) and symbols by a pattern table
(`blackbox/symbols.py:34`).

**The grammar, and the reason this slice drops.** `tree-sitter-pascal` 0.11.0
parses Delphi well enough to be worth measuring, and its licence forbids the
use. PyPI's metadata declares no licence at all: no `license` field and no
licence classifier. The sdist ships `LICENSE.md`, and its first line is "GNU
Affero General Public License, Version 3". The repository
(`jimmckeeth/tree-sitter-pascal`) is AGPL-3.0 in GitHub's own licence field.
A parser compiled into a proprietary binary under AGPL carries a source
disclosure obligation for the work it is combined with. That is the owner's
decision to make and not one to take by adding a dependency, so the slice is
recorded as blocked by licence.

**Measured, for the record and not for adoption.** jrsoftware/issrc (Inno
Setup) at `8da890e`: 257 `.pas`/`.dpr` files, 1,510,249 nodes, 2,129 error
nodes, 169 files clean (65.8%). stascorp/rdpwrap at `a5c64a4`: 4 files, one with
errors (`MainUnit.pas`, 5 error nodes). The grammar is usable; the licence is
what stops it.

**Alternatives.** ANTLR's `grammars-v4` has no Delphi or Pascal grammar (it has
`pascal/examples` and no grammar). Free Pascal's own parser is GPL. So there is
no acceptable grammar today, and the choice is between writing one, which is
weeks of work on the hardest kind of grammar, and keeping the regex layer while
saying so.

**What a parse tree cannot give.** `{$IFDEF}` branches (the tree sees one
branch), `.dfm` binary form files, VCL and RTL receiver types, RTTI and
published properties, and unit initialization order.

**Verdict.** Blocked by licence. The one slice where the technical answer is yes
and the answer is still no.

## G4-005 Oracle Forms

**In the tree today.** `.fmb`, `.mmb` and `.pll` are detected as binary and
discovery-only (`blackbox/detector.py:27`, `BINARY_EXTENSIONS` at line 78). The
modernization plan already names the way out: "Forms XML exports"
(`blackbox/modernization.py:86`).

**The grammar.** There is none. No tree-sitter grammar, no ANTLR grammar in
`grammars-v4`, no PyPI package. What exists in public is a set of small tools
that read the format without a grammar: `edlandm/fmt_parse` (MIT, parses `.fmt`
text into a file tree), `felipebz/zpa-forms-extractor`, `horzsolt/FMBExplorer`
(no licence), and shell scripts that string-match `.fmb` files for table names.
None of them is a grammar, and none of them is maintained as one.

**Measured.** Nothing. I found no public `.fmb` corpus to measure on, and did
not manufacture one, because a made-up form would prove nothing about the format.

**What it would take.** A change to the input contract: the product would have
to require an XML or `.fmt` export produced by the customer's own Oracle tools
(`frmf2xml`), and parse that with an XML parser. That is a real path, it is how
every other tool in this space does it, and it moves the work from "write a
grammar for a binary format" to "accept an export and say what it is".

**What cannot be derived.** From `.fmb`: anything, without a format
specification. From an export: runtime behaviour, trigger firing order, property
inheritance, and LOV and record-group semantics at run time.

**Verdict.** No parse path today. The alternative is an export, and that is a
product decision.

## G4-010 C#/.NET to T-SQL

**What it is.** Not a language: a relation between two parse trees. It needs
C# definitions and call sites (G4-001), SQL objects and statements (G4-002), and
a rule for each way one names the other: EF Core models and `DbSet`, ADO.NET
`SqlCommand` with a literal, a stored procedure name in a string, a connection
string in configuration.

**Today.** Nothing. The import graph and the call layer are per-language and
there is no cross-language edge anywhere in the product.

**Measured.** Nothing, because neither side's edges exist yet in a landed tree.

**What it would take.** Both sides landed first, then a mapping layer whose
every edge is a claim with evidence: a literal command string is evidence, a
string built by concatenation is not, and the second case is the common one in
legacy code.

**What cannot be derived from either tree.** Dynamic SQL built at run time, ORM
conventions that map a property to a column without naming it, and any relation
that only exists in a configuration file or a database.

**Verdict.** Last but one. It cannot start before its two sides land, and it
cannot claim more than they prove.

## G4-011 Oracle Forms to PL/SQL

**What it is.** The relation between form triggers and the PL/SQL they call,
including libraries (`.pll`).

**Today.** Nothing, and the Forms side has no parse path at all.

**Measured.** Nothing.

**What it would take.** G4-005 first, which means an export contract, and G4-006
second. Until then this slice has no left-hand side.

**Verdict.** Blocked behind G4-005. It cannot start, and saying so is the whole
of its status.

---

## What the numbers are, and what they are not

They are the share of files whose parse tree carries no `ERROR` node and no
missing node, on a named tree at a named commit, under `tree-sitter==0.26.1` and
CPython 3.10 on Linux. They are not a measure of understanding: a file can parse
cleanly and still be misread, and a resolver that answers 27% of call sites is
not a resolver that understands the other 73%. The C# row is the model for what
a slice's evidence looks like when it is finished: a red fixture, a branch, an
exit proof, two trees, a merge, and one sentence in the baseline.

## What was not established

- **Nothing was run on Windows.** Every package was checked for a `win_amd64`
  wheel through PyPI's file list and every measurement ran on Linux with the
  same grammar bytes. The product's target platform was not exercised.
- **No Oracle Forms file was measured.** No public corpus was found, and a
  synthetic form would not be evidence about the format.
- **No VB.NET or T-SQL fixture exists in the repository**, so those two
  measurements rest entirely on external trees. Adding a fixture to
  `tests/fixtures/` is the first step for either slice.
- **Only parse success was measured.** Symbols, definitions, call sites and
  refusals were not counted for any slice except C#, whose exit proof already
  has them.
- **The VB.NET grammar's provenance is unresolved**: two PyPI names, one
  repository name, and one of the two publishers ships no licence file.
- **`sqlglot`'s position data was not verified.** If line-level evidence is
  required for T-SQL, that check comes before the adapter is written.
- **The AGPL reading is a licence fact, not a legal opinion.** The obligation
  that follows from it is the owner's to accept or refuse.
- **The PL/SQL grammar was measured on one repository.** 114 files from one
  author is a signal, not a rate.

## Reproducing the measurements

The harness is `scripts/measure_parse.py`, and it is in the tree so that these
numbers can be re-run rather than believed:

    python -m venv /tmp/g4env
    /tmp/g4env/bin/pip install tree-sitter==0.26.1 tree-sitter-c-sharp \
        tree-sitter-plsql tree-sitter-vb-dotnet tree-sitter-sql sqlglot
    /tmp/g4env/bin/python scripts/measure_parse.py --grammar tree_sitter_plsql \
        --ext .pkb,.pks --root /path/to/alexandria-plsql-utils

It walks the tree, parses every file whose extension matches, and counts the
nodes whose type is `ERROR` or that are missing. The trees and commits are named
in each section above; each one is a shallow clone of a public repository, and
the commit is the one `git rev-parse HEAD` returned when it was read on
2026-12-25.

Two grammars have no package and were built from source: `tree-sitter-cobol`
(`gcc -O1 -fPIC -shared -I src src/parser.c src/scanner.c -o /tmp/cobol.so`,
symbol `tree_sitter_COBOL`) and `tree-sitter-tsql` (`src/parser.c` only, symbol
`tree_sitter_TSQL`). `tree-sitter-vb6` was installed from its repository with
`pip install ./`. A grammar built that way is passed to the harness with
`--shared` and `--symbol` instead of `--grammar`.
