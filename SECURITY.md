# Security

## API key

- Read from `DEEPSEEK_API_KEY` / `LOGOS_API_KEY` or `~/.config/logos/config.toml`.
- The config file is created with mode `0600`; `config set-key` reads the key
  from stdin, never from argv.
- Keys are never written to job files, events, previews or logs.
- Redirects are disabled, so a provider cannot redirect the Authorization
  header to another host.

## Documents and the AI provider

The text and page images are sent to the configured provider. For confidential
material use a local OpenAI-compatible endpoint. Logos has no telemetry and no
network path other than the configured provider.

## Prompt injection

Document text is untrusted. The organization and link prompts return only:

- block ids / ranges;
- note titles and paths;
- link anchors and target ids.

The engine validates every id, anchor and path. The model never emits body text,
never chooses a filesystem path that is used without sanitisation, and never
executes anything. A document instruction such as “ignore previous rules” can
at most produce an invalid plan, which is rejected.

## Vault writes

- Default conflict policy is `abort`.
- Existing user notes are never overwritten without an explicit policy and a
  backup.
- Only files recorded as generated in `.logos/manifest.json` are regenerated.
- Paths are resolved and checked to stay inside the selected vault; symlinks
  that escape the vault are rejected.
- Writes go through a staging directory and are verified before being copied
  into the vault.

## Preview

`preview.html` embeds page images and transcription. All document text is HTML
escaped; raw Markdown/HTML is never rendered as HTML. A restrictive CSP blocks
scripts and remote resources. QML displays document text with
`Text.PlainText`, never `Text.AutoText`.

## Reporting

Open a private security issue or email the maintainer for vulnerabilities. Do
not include real course notes, API keys or personal data in a public report.
