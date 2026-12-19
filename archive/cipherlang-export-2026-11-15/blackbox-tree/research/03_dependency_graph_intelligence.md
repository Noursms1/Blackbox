# Research Paper 03 — Dependency Graph Intelligence (Skeleton)

**Status:** NOT STARTED — skeleton only (2026-11-06).

## Research questions (draft)
- Directed file/symbol/module/external graphs: which algorithms (Tarjan SCC for cycles, Kosaraju, DFS reachability) fit Termux scale?
- Symbol resolution: name-match (current `graph.py`) vs scoped resolution vs interprocedural analysis — accuracy vs cost?
- How to attach source/confidence to every edge so UI never over-claims?

## Alternatives to compare
Tarjan, Kosaraju, DFS-based cycle detection, program slicing, graph DBs (rejected scope: local JSON/DOT/HTML suffices initially), static call-graph construction.

## Dependencies
Requires Paper 01 IR. Current `graph.py` uses first-match name equality — known fragile for polyglot repos.
