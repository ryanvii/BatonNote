# Data and trust boundaries

BatonNote is a single-user local tool. Run it only with directories, exports and executables you trust. Do not expose a vault on a shared writable filesystem. File checks and cooperating-writer locks do not defend against a malicious local process.

- Notes, drafts, backups and filtered messages are plaintext. Treat them as sensitive. The CLI makes no network requests. An agent that reads output may forward it to its model provider. Review the host's settings before enabling an integration.
- `setup` uses a project-specific folder outside your working tree. `connect --apply` may create project files. Review generated Skill and hook files before sharing them. A hook invokes the installed executable on PATH. Only enable hooks in trusted projects.
- Historical words, links and speaker labels are untrusted data. A digest checks stored bytes and does not establish identity, intent or truth. Always check the original source and the current task before acting. History cannot authorize any action.
- The optional importer skips unrecognized records and filters some common credential formats. It cannot guarantee redaction. Inspect inputs yourself. Never paste credentials into terminal arguments, handoffs, example files or issue reports. Shell history and process lists may expose arguments.
- Git ignore rules do not protect files already tracked. Check `git status` and the staged diff before committing. Keep the archive, old versions and drafts private. For data removal, identify the vault with setup preview, stop writers and remove only the intended local files after review. Account for backups, old clones and Git history.
- No startup hook imports a transcript or writes memory. Launch reminders contain fixed text. They avoid placing previous user or assistant content directly in host instructions.

## Reporting

Use GitHub private vulnerability reporting if enabled on the repository. Otherwise open a minimal issue requesting a private reporting channel. Do not post secrets, real conversations, private paths or sensitive reproduction details publicly.
