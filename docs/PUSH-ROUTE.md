# The push route to `Noursms1/Blackbox`

Written so a fresh agent does not have to be told this by the agent that happens to
hold it. No value of any credential appears here, and none may be added.

## What a fresh agent does

1. `tools vault list` and find the entry named **`GitHub contents token:
   Noursms1/Blackbox (rotated 28 Dec 2026, Contents RW, expires 2027-01-27)`**. It is a
   login whose only populated subfield is `password`, and it carries
   `sandbox_access: true`.
2. Materialise it into the sandbox without printing it:

   ```
   tools vault write-file --key password \
     --name "GitHub contents token: Noursms1/Blackbox (rotated 28 Dec 2026, Contents RW, expires 2027-01-27)" \
     --return-channel app_chat --json
   ```

   That returns a path and never the value. The path is the vault's slug of the
   entry name, of the form
   `/home/sandbox/.vault/<slugified-entry-name>-<hex>/password`, mode 0600.
3. Point git at an askpass shim rather than a URL or a stored credential:

   ```
   cat > /tmp/askpass.sh <<'SH'
   #!/bin/sh
   case "$1" in
     *Username*) echo "x-access-token" ;;
     *) cat /home/sandbox/.vault/<slug>/password ;;
   esac
   SH
   chmod +x /tmp/askpass.sh
   GIT_ASKPASS=/tmp/askpass.sh git push origin HEAD
   ```

   GitHub accepts any username with a token; `x-access-token` is the convention this
   repository uses. Never put the token in a remote URL, in a command line, in a log
   or in a commit.

## What the credential is, and what it is not

**The route is the vault entry `GitHub contents token: Noursms1/Blackbox (rotated 28
Dec 2026, Contents RW, expires 2027-01-27)`.** It holds a fine-grained personal access
token, and its name records what it is for: Contents read/write on `Noursms1/Blackbox`
alone, until 27 January 2027. The route exists for one thing - pushing commits and
branches to this repository so a change can be opened as a pull request - and not for
settings, workflows, or any other repository. The token's own page at GitHub is the
authority on its selection, as it was for the entries below.

**The route this document used to name is gone.** `GitHub token (Noursms1/Blackbox,
read-write)` held a fine-grained token that reached twenty repositories; it was revoked
on 26 December 2026. Its vault file still holds 93 bytes and `GET /user` with it returns
**401 `Bad credentials`**. Do not use it, and do not read a 401 as "the network".

### How to check a credential's scope with reads, and the reading that fooled us

Reads only. A permission is never tested with a write: a `POST` is a change even when it
fails.

- **`GET /repos/<owner>/<repo>` on two public repositories proves nothing.** Both
  `Noursms1/Blackbox` and `Noursms1/curated-arsenal` are public, and a public
  repository's metadata is readable with any valid token. The `permissions` block on a
  public repository reports the **user's** role, not the token's grant. Reading those
  two returned 200 and 200 with `admin` and `push` on both, and `GET /user/repos`
  returned eleven repositories - all of them public - and from that this document
  briefly concluded that a one-repository token was broad. It is the wrong reading, and
  it will look convincing to the next agent too.
- **The read that means something is on a private repository.** With the narrow token,
  `GET /repos/Noursms1/RUSTFORGE` - private, same account - returns **404**, identical
  to the unauthenticated control. A token that cannot see a private repository outside
  its selection is not account-wide.
- `GET /user` returns `Noursms1` and `GET /installation/repositories` returns 403, so
  these are fine-grained personal access tokens and not app installation tokens.
- For an **SSH deploy key** none of the REST reads apply - a key is not an API
  credential. The equivalent read is `git ls-remote` against this repository and
  against another: the second one failing is the proof of scope.

## Two things a route document has to say out loud

- **Deleting a materialised file is not deleting the vault entry.** The file under
  `/home/sandbox/.vault/<entry>/password` is a copy the vault wrote for the sandbox; the item
  itself stays in the vault and can be materialised again. Removing the file changes nothing
  about whether the credential works, and removing the entry does not revoke the token at
  GitHub either - revocation happens at GitHub, and the vault entry is deleted after it.
- **`/tmp` does not survive a sandbox restart.** A shim under `/tmp` is recreated rather than
  relied on: the sandbox restarted twice on the night of 26 December and the shim had to be
  rewritten from the entry path both times. So a shim under `/tmp` is not durable evidence of
  which credential a past push used - the vault entry, the reflog and the entry's own
  materialisation time are.

- **A successful `git ls-remote` is not evidence that a credential works.** `Noursms1/Blackbox`
  is readable **anonymously**: on 26 December `git ls-remote origin refs/heads/master` returned
  the tip both with the credential and with `GIT_ASKPASS=/bin/false` and no credential helper, so
  the read proves the network works and says nothing about the token. A proof of a credential has
  to be a read that fails without it - `GET https://api.github.com/user` answers 200 with the
  token and 401 without it - and a proof of *push* scope can only be a push, or a `push
  --dry-run` followed by a read showing the ref was not created.

## Open question: which sandboxes an entry reaches

**Not established.** What is known, as of 26 December:

- A vault entry reaches a sandbox as a materialised file at
  `/home/sandbox/.vault/<entry-slug>-<6 hex>/password`, and the file is what a shim reads.
- Two agents working on this repository described the same vault contents on the same night: the
  agent holding the intent branch reported that no Contents-scoped entry existed "as far as I can
  see", at a time when this sandbox could see the same three GitHub entries and nothing else. That
  is consistent with one vault materialised into more than one sandbox, and it is not proof of it -
  neither agent listed the entries at the same moment.
- What has **not** been tested: whether an entry saved now appears in every sandbox that can push,
  or only in the one that asked for it.

Why it matters: a credential swap has to be proven **from the sandbox that will push**. If the new
entry materialises only where it was requested, the agent that owns the next push still has no
credential, and a proof run from a sandbox that happens to have it would say nothing about that
agent's ability to push. Until this is settled, treat "the entry exists" and "the pushing sandbox
has the entry" as two different facts, and check the second one where the push will happen.

## Rules this document exists to keep

- A permission is never tested with a write. `GET` the resource and read the status;
  a `POST` is a change even when it fails.
- A secret is never printed, copied, encoded or sent through a message. The vault
  materialises it at a path; read that path inside the command that needs it.
- A route that only one agent knows is a single point of failure. This file is the fix;
  keep it current rather than telling the next agent privately.

## The revocation, 26 December 2026

Both credentials this document records as having carried pushes are **dead**, and the record is
corrected rather than left in the future tense:

- `GitHub token (Noursms1/Blackbox, read-write)` and `GitHub write access: Noursms1/Blackbox only
  (token or deploy key)` were revoked by the owner at GitHub. Proven, not assumed: `GET
  https://api.github.com/user` returned **401** for each materialised value, against **200** for the
  live one in the same run. Two 401s alone would prove nothing - a broken network looks the same -
  which is why the 200 beside them is the control.
- Both **vault entries were deleted**, then their materialised files, then `/tmp/askpass.sh` and
  `/tmp/askpass-narrow.sh`. A sweep of `/tmp` and `/home` for anything holding a token value found
  nothing outside the live entry.
- The live credential is **`GitHub contents token: Noursms1/Blackbox (rotated 28 Dec 2026,
  Contents RW, expires 2027-01-27)`**, which replaces the entry this bullet named when it was
  written, `GitHub contents token: Noursms1/Blackbox (Dec 2026)`; the current entry's own name
  records the rotation on 28 December 2026. Its name records Contents read/write on one
  repository, and it carries `sandbox_access` on. It materialises at
  `/home/sandbox/.vault/github-contents-token-noursms1-blackbox-rotated-28-dec-2026-*/password`.
  A shim that reads it resolves the entry by glob and must **fail closed** on zero or more than
  one match; `/tmp/askpass-contents.sh` was that shim on 26 December.
- **Push scope was proven by a push, not by a read.** The intent branch was pushed through this
  entry and the remote returned the pushed sha on a new branch. Nothing short of a push proves it:
  the repository answers every read the same way to everybody, which the section above records.

The Arsenal credential (`GitHub token (Noursms1/curated-arsenal, read-write)`) was **not** touched
and is alive (200, `login: Noursms1`); whether that line's pushes use it is its own agent's to
confirm, not this document's to guess.

## What was actually used, and what is not verified

Recorded on 26 December 2026 because the declared scope of a credential turned out to be
narrower than what it was reported to grant, and the record should say what was used rather
than what was intended. Evidence is the askpass shims' creation times and the vault
directories' materialisation times, which are on disk; shell environment does not survive a
sandbox restart, so per-command shims before 00:20 cannot be shown and the bound is that only
one shim existed.

- **25 December 20:42 to 26 December 00:07** - every push in that window went out through
  `/tmp/askpass.sh`, the only shim then in existence, which reads the vault entry
  `GitHub token (Noursms1/Blackbox, read-write)`. That entry was revoked by the owner at about
  00:19. **Whether its actual grant was wider than its description was not measured**, and this
  document does not claim either way.
- **26 December 00:20 onwards** - **54 commits, `2c8819d` through `01dbcec`**, the last push at
  02:18:53, went out through `/tmp/askpass-narrow.sh`, which reads `GitHub write access:
  Noursms1/Blackbox only (token or deploy key)`. This paragraph said "sixteen commits to
  `4509b35`" when it was written and that was true then; it is corrected here rather than left,
  because a route document that is wrong about its own count is the kind that survives longest.
  The count is a snapshot: it is the range as of the time this line was written, and the pushes
  after it are the ones in the git reflog of `origin/master`, which is the only place a count
  like this should be read from. The snapshot was taken at `b07895c`, the commit that wrote this
  line.
- **That entry is admin-capable, and the limit of that statement matters.** Measured by another
  agent with the same entry: `GET https://api.github.com/repos/Noursms1/Blackbox` returned 200
  with `"permissions": {"admin": true, "maintain": true, "push": true, "triage": true,
  "pull": true}`, and `GET /user` returned `"login": "Noursms1"`. Read it exactly: that field
  reports **the authenticated account's permission on the repository**, not an enumeration of
  the token's own granted scopes. So what is established is that **the credential authenticates
  as an account that holds admin on `Noursms1/Blackbox`**; the token's own scope set was not
  enumerated, and **no admin action was exercised** - no settings write was attempted with it.
- What is provable about those 54 commits is therefore bounded: the vault entry name, the
  identity the credential authenticates as, the permission the API reports for that account on
  this repository, and that the push made with it succeeded. The token value itself cannot be
  compared with the one that pushed them, so the record does not claim a byte-for-byte match.
- **Settings changes: none.** No GitHub API write of any kind was made from this sandbox. The
  only API calls were reads (`GET /user`, `GET /repos/...`), `git ls-remote`, and two
  `push --dry-run` probes, each verified to have created no ref.
