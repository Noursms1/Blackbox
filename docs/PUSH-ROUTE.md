# The push route to `Noursms1/Blackbox`

Written so a fresh agent does not have to be told this by the agent that happens to
hold it. No value of any credential appears here, and none may be added.

## What a fresh agent does

1. `tools vault list` and find the entry named **`GitHub write access:
   Noursms1/Blackbox only (token or deploy key)`**. It is a login whose only populated
   subfield is `password`, and it carries `sandbox_access: true`.
2. Materialise it into the sandbox without printing it:

   ```
   tools vault write-file --key password \
     --name "GitHub write access: Noursms1/Blackbox only (token or deploy key)" \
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

**The route is the vault entry `GitHub write access: Noursms1/Blackbox only (token or
deploy key)`.** It holds a fine-grained personal access token. The owner created it
with Repository access set to *Only select repositories* and `Noursms1/Blackbox`
selected - one repository - and that token page is the authority on the selection.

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

## Rules this document exists to keep

- A permission is never tested with a write. `GET` the resource and read the status;
  a `POST` is a change even when it fails.
- A secret is never printed, copied, encoded or sent through a message. The vault
  materialises it at a path; read that path inside the command that needs it.
- A route that only one agent knows is a single point of failure. This file is the fix;
  keep it current rather than telling the next agent privately.
