# The push route to `Noursms1/Blackbox`

Written so a fresh agent does not have to be told this by the agent that happens to
hold it. No value of any credential appears here, and none may be added.

## What a fresh agent does

1. `tools vault list` and find the entry named **`GitHub token (Noursms1/Blackbox,
   read-write)`**. It is a login whose only populated subfield is `password`, and it
   carries `sandbox_access: true`.
2. Materialise it into the sandbox without printing it:

   ```
   tools vault write-file --key password \
     --name "GitHub token (Noursms1/Blackbox, read-write)" \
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

Checked on 26 December 2026 with reads only, against the GitHub API:

- it authenticates as the **user `Noursms1`** - `GET /user` returns the account, there
  is no `x-oauth-scopes` header, and `GET /installation/repositories` returns 403 - so
  it is a fine-grained personal access token, not a deploy key and not an app
  installation token;
- it carries `admin`, `maintain`, `push`, `triage` and `pull` on **20 repositories**,
  including `Noursms1/Blackbox` and `Noursms1/curated-arsenal`. It is **not scoped to
  this repository**, so it is not the narrow route it is often assumed to be.

The vault also holds an entry named **`GitHub write access: Noursms1/Blackbox only
(token or deploy key)`**, which is named for the narrow route. As of 26 December 2026
it holds a ten-character password and no username, which cannot be a GitHub token (40
characters at the shortest, 93 for the one above) or an SSH private key. It is not a
usable route until it holds one.

## Rules this document exists to keep

- A permission is never tested with a write. `GET` the resource and read the status;
  a `POST` is a change even when it fails.
- A secret is never printed, copied, encoded or sent through a message. The vault
  materialises it at a path; read that path inside the command that needs it.
- A route that only one agent knows is a single point of failure. This file is the fix;
  keep it current rather than telling the next agent privately.
