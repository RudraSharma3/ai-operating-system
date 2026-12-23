---
name: audit-security
description: Audit a codebase or feature for exploitable security problems. Use when the user asks for a security check, before a launch or client delivery, or after adding login, payments, uploads, admin screens or AI features.
---

# Audit security

1. Run `python3 .ai-os/scripts/ai_os.py scan . --history` for committed credentials and missing guardrails.
2. List every way in: routes, webhooks, jobs, uploads, admin tools. For each, check:
   - **Identity**: is login required, on the server?
   - **Permission**: can user A read or change user B's record by changing an ID?
   - **Input**: does it reach SQL, a shell, a file path, HTML or an outgoing URL unescaped?
   - **Output**: do responses or logs contain passwords, tokens or other people's data?
   - **Abuse**: can login, reset, or a paid API be called without limit?
3. Check webhooks verify signatures, cookies are HttpOnly and Secure, and debug mode is off in production.
4. If the product uses a language model: treat its output, and any text it reads, as untrusted. It must not be able to trigger a privileged action by itself.

Confirm each finding by tracing the code path, or by a harmless test in a local environment. Never test against production or systems the user does not own.

Report severity, `file:line`, how it would be abused, and the fix. If you find a live credential, tell the user to rotate it first, and never repeat its value.

State what you did not cover. This is not a penetration test or a certification.
