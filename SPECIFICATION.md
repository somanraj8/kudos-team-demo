# Kudos system specification

## Functional requirements

**Initial scope.** A signed-in employee selects a colleague, writes a short appreciation message and shares it on the internal dashboard. All authenticated colleagues can read the latest messages.

**Review and refinement.** The original idea would leave inappropriate posts visible indefinitely. An administrator needs a reversible visibility decision and a separate deletion action. The revised design adds a visibility flag, an administrator-only review screen, a moderation history and safeguards against accidental repeats and spam.

### User stories and acceptance criteria

| ID | As a colleague or administrator, I can… | Acceptance test |
| --- | --- | --- |
| 1 | Sign in and sign out | Verify credentials against a stored hash. Signed-out visitors see only the sign-in form. Signing out clears the session. |
| 2 | Choose another employee | Show a named list excluding myself. Reject unknown or self recipients on the server. |
| 3 | Send public appreciation | Accept 1–500 characters after trimming. Reject an identical message to the same recipient within 60 seconds, ignoring case and repeated spaces. Permit up to five posts per sender per minute. |
| 4 | Read recent kudos | Show the sender, recipient, text and time. Display the ten latest visible posts first, with a link to older results. Show a helpful empty state. |
| 5 | Moderate as an administrator | Require a reason of 1–200 characters. Hide or restore a post, or confirm deletion. Deletion removes the text and retains a minimal audit record. Regular employees cannot view hidden posts, access moderation or change visibility. |
| 6 | Use a phone or desktop | Provide labelled fields, visible keyboard focus, wrapping text and a layout that stacks on narrow screens. Display actionable errors without exposing system details. |

## Technical design

Use a single Flask application with Jinja templates, responsive CSS and SQLite. Server-rendered forms support the entire workflow without JavaScript. “Public” means visible to authenticated employees only. All demonstration accounts are synthetic.

### Database schema

| Table | Fields and constraints |
| --- | --- |
| users | id INTEGER primary key, username TEXT unique, name TEXT, password_hash TEXT, role TEXT restricted to employee or admin |
| kudos | id INTEGER monotonic primary key, sender_id and recipient_id INTEGER referencing users, message TEXT, normalized TEXT for duplicate checks, created_at INTEGER UTC seconds, is_visible BOOLEAN default true, moderated_by nullable user reference, moderated_at nullable UTC seconds, reason_for_moderation nullable TEXT. Reject self-recognition. |
| moderation | id INTEGER primary key, kudos_id INTEGER retained as a historical identifier even after deletion, actor_id INTEGER referencing users, action TEXT, reason TEXT, created_at INTEGER UTC seconds. Store no copy of the message. |

Enable foreign keys. Index visible posts by descending ID and submissions by sender and time. Serialize checks and writes in the same transaction. Update the post and append a moderation event atomically.

### HTTP interface

| Route | Inputs and response |
| --- | --- |
| GET /login, POST /login | Username and password. Return HTML or redirect to the dashboard. Invalid credentials return 401. |
| POST /logout | Clear the session and redirect to sign-in. |
| GET / | Optional positive integer before cursor. Render visible posts and the composer. |
| POST /kudos | recipient_id and message. Redirect after creation. Reject bad input with 400, duplicates with 409 and excessive submissions with 429. |
| GET /moderation | Administrator only. Same cursor logic, including hidden posts. |
| POST /moderation/&lt;id&gt; | Administrator only. Accept action hide, restore or delete and reason. Delete also requires confirmation. Unknown posts return 404 and stale actions return 409. |

### Interface, security and operations

The dashboard pairs a compact composer with a feed of recognition cards. Moderation reuses the feed with visibility labels and reason forms. Keep messages as plain text and escape template output. Check roles from the database and validate CSRF tokens on every POST. Invalid tokens and unauthorized roles return 403. Use an environment-provided signing key, HTTP-only SameSite cookies and password hashing. Do not cache authenticated pages. Log failures without message contents or credentials. Return a generic error on unexpected failures.

## Implementation plan

1. Build the database schema, connection lifecycle and synthetic account setup. Use temporary databases for tests.
2. Add authentication, session handling, CSRF checks and role enforcement on top of the database.
3. Implement the colleague selector, validation, transactional submission and paginated feed.
4. Add administrator-only moderation and audit history. Test deletion separately from hiding.
5. Apply responsive styling and run integration tests for access control, validation, escaping, duplicates, throttling, pagination, visibility, deletion and audit history.
6. Package setup instructions, tests and the specification. Keep credentials and local data outside version control. Run locally for demonstration. Before a staff rollout, configure organisational identity, HTTPS, secure cookies, rate limiting at the gateway, backups, retention rules and production hosting. Reassess the database if concurrent writes increase.
