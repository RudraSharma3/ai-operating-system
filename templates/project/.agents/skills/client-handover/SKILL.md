---
name: client-handover
description: Prepare a finished project for delivery to a client, with an audit, runbook, ownership transfer and acceptance checklist. Use when the user is about to deliver, hand over or close out a client project.
---

# Hand over to a client

The client must be able to run, change and recover the project without you.

1. **Prove the state.** Use the `prove-done` skill on the agreed scope. Then create the report:
   `python3 .ai-os/scripts/ai_os.py scan . --history --html handover-report.html --client "<name>" --prepared-by "<you>"`
   Fix every critical finding before delivery.
2. **Test the setup guide.** Follow the README in a clean folder. Correct every step that needed knowledge from your head.
3. **Write `docs/HANDOVER.md`**:
   - what was delivered, against the agreed scope
   - how to run, deploy, roll back and restore a backup
   - services used, who owns and pays for each account
   - names of required environment variables, never values
   - known limits and open issues, stated openly
   - support terms: `[to be agreed]` unless the user gave them
4. **Transfer ownership**: repository, hosting, domain, payments, email, API accounts. Credentials go through a password manager. Rotate any that you keep a copy of.
5. **Acceptance**: a short list of actions the client performs, each with the result they should see, and a place to sign off.

Do not hide unfinished work. List it under known limits with what is needed to finish it.
