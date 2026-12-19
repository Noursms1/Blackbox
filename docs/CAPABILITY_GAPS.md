# Capability gaps: how the tool learns what it cannot read

A report that says "not analysed" is honest and useless. The rule this file
describes is the opposite of pretending: the tool states what it could not read,
what each file turned out to be, and which adapter would close the largest real
gap. The next adapter is then chosen from that record, not from a hunch.

## What every run produces

`capability_gaps.json` and `capability_gaps.md` in the output directory:

| Field | What it says |
| --- | --- |
| `files_analysed`, `files_total`, `coverage_percent` | the size of the gap |
| `gaps[]` | per extension: how many files, what the content sniff found, whether it is worth an adapter, and a note |
| `gaps[].examples` | the actual paths, so the claim can be checked |
| `next_adapter` | the single largest gap that a new adapter would close, with the evidence that chose it |

Copy the record into `gaps/` in this repository after a run you care about. A
series of records is what turns "we should support more languages" into "twelve
runs, and .vue is the gap that keeps appearing".

## How a file is identified

Two steps, in this order:

1. **By extension.** The detector's table names the language, the category, and
   the adapter maturity.
2. **By content, when the extension is unknown.** The sniffer reads magic
   numbers, then the text: HTML doctype, JSON that parses, CSS blocks, a
   shebang, script statements, a single-file component, licence wording, an
   ignore file. Every identification carries the evidence that produced it, and
   a file it cannot place is reported as unidentified rather than given a
   convenient type.

## What is understood, and what is not

| Format | Status | What a zero count means |
| --- | --- | --- |
| Visual Basic 6, Delphi, COBOL, PL/SQL, Classic ASP, Legacy PHP | heuristic | no rule fired; not that the code is compatible |
| JavaScript, JSON | heuristic | no rule fired; the adapter reads structure, not behaviour |
| HTML | heuristic | no rule fired; the page's forms, fields and assets were read |
| CSS | understood, nothing to analyse | the file was read; there is nothing in it to analyse |
| Images, licences, repository control files | read and accounted for | nothing to analyse, and no gap |
| Anything else | not analysed | a statement about this tool, not about the code |

The per-adapter table is printed in every report, so the limit is stated next to
the count it limits.

## Adding the next adapter

1. Read the gap record: which extension, how many files, what they turned out to
   be.
2. Write the adapter against the `LanguageAdapter` contract, and register it.
3. Give it an honest `maturity` label, and add its row to the limit table so the
   report keeps saying what a zero means for it.
4. Add a fixture and a test that proves the adapter reads what it claims, and one
   that proves an unreadable file is still reported as a gap.

No stage of this pipeline may claim to work because a field exists for it. The
`pipeline` block in every report marks each stage built, partial or not built,
and says what it produces.
