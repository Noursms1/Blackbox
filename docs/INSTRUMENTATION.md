# Runtime recording: what can be proven, and what cannot

A trace is evidence only if a run produced it. This document records which
languages Blackbox can record a real execution event from, by what mechanism, and
what has actually been proven in this repository rather than argued.

## Proven today: Python

`blackbox record --project <path> --out <trace> <script.py>` runs the script under
the interpreter's line tracer (`sys.settrace`, standard library, no dependency)
and writes a `blackbox-trace/v2` document with the events, the project's sha256
and what the run watched.

Proof on a three-file project, recorded and then analysed:

| File and line | Why | State |
| --- | --- | --- |
| `app.py:3` | module-level assignment, ran at import | `OBSERVED_EXECUTION` |
| `util.py:6` | file imported and watched, function never called | `OBSERVED_NOT_EXECUTED` |
| `extra.py:1` | never imported, so never watched | `INSUFFICIENT_COVERAGE` |

What Python recording can prove: every line executed in a Python frame inside the
project. What it cannot: anything outside the interpreter (C extensions, child
processes, database triggers), and any file the run never imported.

## Every other language Blackbox reads

The environment this was checked on is Linux, with `python3`, `java` and `node`
present and `php`, `dotnet`, `mono`, `wine`, `xdebug` and `gdb` absent.

| Language (as detected) | Mechanism that would record it | Status here |
| --- | --- | --- |
| Python | `sys.settrace` line events, standard library | **proven** |
| Java | JVMTI agent, or `-javaagent` coverage (JaCoCo) | needs a named tool we do not ship; `java` is present, no agent |
| Ruby | `TracePoint` (`:call`, `:line`, `:return`) under a Ruby runtime | no `ruby` here, so no event has been recorded; the call graph reads Ruby, the recorder does not |
| Go | `go test -coverprofile` records executed blocks, not lines; `runtime/trace` is coarser still | `go` 1.26.6 is present, so the mechanism is reachable, but no run has been recorded here and no line-level state can be claimed from a coverage profile; the call graph reads Go, the recorder does not |
| JavaScript / TypeScript | V8 inspector protocol (`node --inspect`) or istanbul | needs a small CDP client we do not have; `node` is present |
| PHP | Xdebug or a PHP userland tick function | `php` and `xdebug` absent |
| C# / .NET | CLR profiling API, `dotnet-trace` | `dotnet` absent |
| Visual Basic 6 (`.bas`, `.frm`, `.cls`, `.ctl`, `.vbp`) | VB6 IDE debugger (interactive), or WinDbg on Windows with VB6 debug symbols; no tracing API exists in the runtime | **not proven, and not provable here**: needs Windows and the VB6 runtime; no wine or mono |
| Classic ASP (`.asp`, `.asa`) | IIS on Windows, with debug flags | needs Windows and IIS |
| VBScript | `cscript //x` on Windows | needs Windows |
| Delphi / Object Pascal | compiled native code; would need debug information and a Windows debugger, or source instrumentation | not available here |
| Visual FoxPro | proprietary runtime, Windows | not available here |
| COBOL | GnuCOBOL runtime tracing (`COBSW=+TRACE`) or IBM run units | `cobc` not installed |
| Fortran | compiler instrumentation (`gfortran -finstrument-functions`) | `gfortran` not installed |
| Oracle PL/SQL | `DBMS_TRACE` in the database | no Oracle instance here |
| SQL, JCL | the database or the mainframe job log | out of reach |
| HTML, CSS, Markdown, configuration | not executable | never |

**VB6 gets no approval without an actual experiment.** No experiment has been run,
so nothing here claims VB6 can be recorded. The mechanism above is what would be
tried first, on Windows, and until it produces an event it is a hypothesis.

## The rules a recording has to meet

- an event is a real observation, with a file, a line and the run it came from;
- coverage limits are explicit: what was watched, whether absence would have been
  recorded, and what was not watched;
- a trace that names the tree it was recorded against is checked against the
  analysed tree's sha256, and a mismatch stops the run;
- `NOT_OBSERVED` is never converted into `OBSERVED_NOT_EXECUTED`. Silence is not
  a negative observation, and the calibration harness scores only the two states
  that are observations.
