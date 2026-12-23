# Records for curated-arsenal's own skills/ registry

These are the copies of Blackbox's skill records that answer questions about
curated-arsenal, meant to be committed into curated-arsenal under `skills/` in
the same PR that the answer belongs to. The CI gate in curated-arsenal reads
records from its own tree, and a job in one private repository cannot read
another's files, so the enforced copy lives where it is enforced.

Same content as the record in Blackbox's registry: the question, the answer,
`answered_by`, `method`, `method_limits`, `cannot_answer`, `checked_by`, and the
`tree` block naming the commit the answer was measured on. If the two copies ever
disagree, the curated-arsenal one is what a reviewer will read.

Only records whose `tree.is_current_main` is true are copied here. A record
measured on an older tree is re-measured first, because a stale record in the
repository that enforces it is worse than no record.
