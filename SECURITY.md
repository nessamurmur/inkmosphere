# Report a security concern

Please keep suspected vulnerabilities out of public issues, discussions and
pull requests. Inkmosphere has no declared long-term support window. Include
the revision or build you tested.

## Private report

Use **Security → Report a vulnerability** on the upstream repository if
available. Otherwise use an established private channel with a maintainer.
If neither route exists, ask a maintainer for a private reporting channel
without including the details. No public report or secret is needed to ask.

Include the operating system, input method, affected boundary, expected and
observed behavior, and a minimal reproduction with synthetic data. Useful
examples include private ink outside a shared region, an unexpected receiver,
a preview that survives without Keep, or a recording that continues after
cancellation. Give maintainers time to reproduce and coordinate a fix.

Never attach a real journal, microphone recording, project conversation,
private URL, live share request or credential. If an example needs two
clients, use disposable fixtures under your control.

## While using Inkmosphere

Build from a source you trust. Keep OS protections and coding-client approvals
in place. Treat any drawing or transcript as untrusted input. A request to
review a diagram gives no permission to run code. Review the selected chat,
proposed patch and tests before approving changes. Read [what leaves the
paper](PRIVACY.md) before working on a sensitive project.
