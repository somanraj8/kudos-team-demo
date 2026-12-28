# Kudos

A small, server-rendered appreciation board for an internal team. Employees can thank a colleague and read recent posts. Administrators can hide, restore or permanently delete a post with a documented reason.

See [the specification](SPECIFICATION.md) for the original scope, moderation refinement, acceptance criteria, data model and implementation plan. Built with AI assistance using Flask, SQLite and standard HTML forms. All demo accounts are fictional.

## Run locally

Use Python 3.12 and a POSIX terminal in this folder.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export KUDOS_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python -m flask --app app init-demo
python -m flask --app app run --host 127.0.0.1 --port 5050
```

At the initialization prompt, choose a throwaway demo password of at least 12 characters. This password applies to all three synthetic accounts. Keep the app on localhost. Visit [the team board](http://127.0.0.1:5050/). In a new shell, set a signing key again before launching. Changing keys signs everyone out. Run `init-demo` only once per database.

1. Sign in as **sky**, select **fern** and post an appreciation message.
2. Sign out, then sign in as **fern** to see the public post.
3. Sign in as **wren** to review the post. Enter a reason and hide it. Check the main board and restore the post from the review screen. Permanent removal requires explicit confirmation.
4. Try a repeated post and verify that the form rejects it within one minute.

## Test

```sh
python -m unittest -v
```

The tests create isolated temporary databases and generate fresh credentials. They exercise sign-in, sign-out, CSRF, access control, escaping, recipient validation, message limits, duplicate and spam checks, feed pagination, moderation and the audit history.

## Scope

The demo stores data under `instance/`. The review log retains reasons, administrator IDs and timestamps after a deletion. Keep personal details out of reasons. The rate limit counts retained submissions in the last minute. Deleted posts no longer count.

Before any deployment, replace demo accounts with organisational sign-in, configure a stable signing key through secret management, set `KUDOS_HTTPS=1` behind HTTPS, add login throttling, and use a production WSGI service. Review retention, backup, logging and moderation access before accepting real staff data.
