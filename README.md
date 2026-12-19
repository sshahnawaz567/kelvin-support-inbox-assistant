# Kelvin support inbox assistant

A local Python prototype for the supplied support inbox. It matches service requests to the ticket export, prepares drafts and routes exceptions for human review. No email is sent and no external model or API is called.

## Architecture

The current prototype reads a JSON export. It has no live mailbox connection.

```text
client-inbox.json (emails + ticket snapshot)
                  |
                  v
          process_inbox.py
                  |
       Read subject and body
                  |
                  v
     Local rules / intent screening
                  |
       Extract exact ticket IDs
                  |
       Match snapshot if possible
                  |
                  v
            Routing decision
       +----------+-----------+
       |          |           |
       v          v           v
  Draft for    Human /     Urgent or
  review       team route  restricted review
       |          |           |
       +----------+-----------+
                  |
                  v
    results/inbox-results.json
                  |
               review.py
                  |
     Approve / reject / edit draft
                  |
                  v
       results/reviews.json
```

Every message receives a result with a pending approval status. For example, `m05` matches `SR-40087` and gets a status draft for review. `m08` routes to restricted review, and `m11` routes to urgent review. Routes are recommendations in the output file. No team notification or email delivery occurs.

### Future production architecture

A guarded agentic workflow could connect to a live, read-only ticket API and use verified context to propose replies. Privacy screening and access controls should run before any model call. Human approval remains necessary for sensitive, uncertain and high-risk cases.

```text
Support mailbox / API
          |
          v
 Privacy screening and access controls
          |
          v
   Guarded agent router <--> Read-only live ticket API
          |
     Validate draft and risk
          |
     +----+----------------+
     |                     |
     v                     v
 Low-risk draft       Human approval
     |                     |
     +----------+----------+
                |
         Audit and monitoring
```

This is a proposed extension. The current implementation uses local rules and a snapshot, with no agent, live API or sending capability.

## Run

Install Python 3.10 or newer. No third-party packages or API keys are needed.

```sh
python process_inbox.py
```

On Windows, use `py -3 process_inbox.py` if your Python launcher is named `py`.

The command writes `results/inbox-results.json` with one entry per message. Each entry includes the intent, exact ticket match if available, recommended action, reason, draft if appropriate and pending approval status. The input fixture replaces the sample identity and phone numbers with dummy values for public sharing. Other sample content is invented.

To use another local file and output path:

```sh
python process_inbox.py path/to/inbox.json path/to/results.json
```

The review command below uses the bundled input and default results path.

## Review

Open the results file and check the message against the authorized source system. Verify identity, ownership and current ticket state before approving a draft. A reviewer can record a decision locally:

```sh
python review.py m05 approve reviewer-name
python review.py m05 reject reviewer-name
```

For a correction or a case with no draft, write a sanitized reply to a local text file and pass its path:

```sh
python review.py m02 approve reviewer-name edited-draft.txt
```

Approvals are recorded in the ignored `results/reviews.json` file. The command checks that the result still matches the current input and draft. Restricted identity cases must be handled in the authorized secure workflow. Approval records are local demonstrations without authentication or email delivery. Reviewers must verify edited text themselves. Urgent cases still need immediate handling through the safety process.

## How decisions work

Rules run locally, with sensitive identity and safety screening before ordinary service intent matching. Exact ticket IDs are normalized from forms such as `sr 40133`. Repeated contacts, complaints, misconduct, refunds, cancellations, vendor invoices, sales outreach and installation enquiries receive separate actions. Missing or ambiguous IDs are never guessed. Scheduled drafts describe the exported record and require a reviewer to check the live system.

The rules cover the sample's English and some Hinglish phrases. They can miss paraphrases and sensitive information. The screening is not a comprehensive data-loss prevention system. Raw message bodies are omitted from results, but the input file still contains message content and must be protected in real use. The prototype has no access controls, live ticket integration, sending capability or production audit system.

## Verify

```sh
python -m unittest -v
```

Tests cover complete sample processing, exact ticket lookups, sensitive and safety routing, incomplete IDs, repeat contacts, duplicate ticket rejection and review approval. The client note is in [client-note.md](client-note.md).

## Next change

Replace the snapshot with an authenticated, read-only live ticket lookup and integrate the review queue with the support system. Add access controls, retention rules and representative evaluation before considering any automatic sending.
