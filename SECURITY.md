# Security notes

This repository is public. That single fact drives everything below.

## What a public log means

The run log of a public repository can be read by anyone on the internet, with
no account, while the run is happening and afterwards. It is a publication, not
a debug console.

Consequences:

- **Nothing sensitive may be printed.** Not a password, not a token, not a
  cookie, not a signed URL, not the dispatch payload, not a user's message text.
  A single `console.log`, `print`, `echo`, `set -x`, or a failing command that
  echoes its own arguments, is enough.
- **The dispatch payload is never echoed.** It arrives as
  `${{ toJSON(github.event.client_payload) }}` and goes straight into a file
  with `printf` and `umask 077`. It is never `cat`-ed, never put on a command
  line, and never expanded into a variable that a later `echo` could print.
  GitHub also stores the payload with the run, which is the other reason no
  credential belongs in it.
- **`::add-mask::` is defence in depth, not a guarantee.** It hides one exact
  string. It does not hide the same value base64-encoded, URL-encoded, split
  across two lines, printed with a prefix, or printed with `set -x` before the
  mask was registered. It is a safety net under correct code, never a
  replacement for it.
- **Masking happens first.** The first step of the workflow masks the PAT, the
  HMAC secret, the private repo name, the Worker URL and the user id, before
  anything else runs. Credential values are masked by
  `scripts/fetch_credentials.py` the moment they arrive, before they are
  written to disk.
- **Secrets never reach logs through the environment either.** Values are
  passed as step `env:` entries, never interpolated into a `run:` script body,
  so a shell error message cannot print one.
- **The result file is posted, so it must be clean.** `workshop.run` writes only
  a status, a duration, output file names and sizes, and a short error message.
  Never a payload, never a prompt, never a credential.

## The layers, and what each one actually buys

| Layer | Stops | Does not stop |
| --- | --- | --- |
| `repository_dispatch` only | Anyone without a token starting a run | A stolen dispatch token (Contents: write) |
| Token scoped to `kairo-runner` | The dispatch token touching the code repo | Someone rewriting this workflow if they also get a push |
| Branch protection on `main` | Silent edits to `run-job.yml` | A merged PR you approved without reading |
| `permissions: contents: read` | The default token writing anything | The private PAT, which has its own scope |
| `persist-credentials: false` | The PAT sitting in `.git/config` for later steps | A step that reads the PAT from `env:` |
| Credentials fetched per job | A password in a payload, in run history, in this repo | A password printed by your own code |
| `::add-mask::` | An accidental echo of a known value | Any transformed copy of that value |
| Redactor in `workshop.run` | Known secrets and long tokens in log lines | Data that is sensitive but not secret |
| Screenshot host allowlist | A callback pointing at an attacker's host | A URL on an allowlisted host that 404s |

## What is deliberately not here

- No application code. Anyone can read this repository; the workshop stays in
  `kairo-workshop`.
- No `pull_request`, `issue_comment`, `workflow_dispatch` or `schedule`
  trigger. Every one of them is a way for someone else to spend your minutes or
  run your PAT.
- No third-party actions. Only `actions/checkout`, `actions/setup-python` and
  `actions/cache`, pinned to a major version.
- No secrets in this repository. Six Actions secrets, and a repo variable would
  have been readable.

## If something leaks

Assume it is already public. Rotate, then clean up.

1. **Rotate the exposed value.**
   - Password: change it at the site. The stored copy becomes worthless.
   - `PRIVATE_REPO_PAT`: revoke at GitHub -> Settings -> Developer settings,
     issue a new token, update the secret.
   - Dispatch token: revoke and reissue in the Worker.
   - `BROWSER_AGENT_SECRET`: change it in the Worker and in GitHub Secrets in
     the same minute, or every callback fails signature checks until both agree.
   - `CREDS_KEY`: rotating it makes every stored credential undecryptable, which
     is the correct outcome after a leak.
2. **Delete the run and its logs.** Actions -> the run -> **...** -> **Delete
   run and logs**. This removes the public log page. It is cleanup, not
   mitigation: a public log can be cached or scraped within seconds, so step 1
   is the step that matters.
3. **Check the blast radius.** What could the value reach? The private PAT reads
   one repository; the dispatch token writes one public repository; the HMAC
   secret forges callbacks and credential requests for 300 seconds at a time.
4. **Check the other runs.** If a secret was printed once, it may be in older
   logs too. Search the repo's runs for the value, not just the newest one.
5. **Write it down.** What printed it, which layer should have caught it, and
   what changes.

## Reporting

There is no bug bounty here and no security team. If you find a problem in this
setup, open a private security advisory on the repository (Security -> Report a
vulnerability) rather than a public issue.
