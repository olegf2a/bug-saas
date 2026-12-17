# Checkout/payment 500s surfaced via the triage pipeline

## Symptoms

- An incident comes in through `POST /bug-reports` (typically `source="sentry"`) with a title
  like `"Checkout fails with 500 on payment confirm"` — the same example ticket used in
  `README.md`'s "Triage (LLM classification)" section.
- Several near-duplicate reports arrive in a short window: the checkout path tends to fail for
  every affected user at once, so on-call sees a burst rather than a single report.
- Running `POST /bug-reports/{id}/triage` against one of them typically returns `severity:
  "critical"` or `"high"`, `category: "bug"`, and `suggested_actions` naming things like
  "page on-call", "check recent deploy", "consider rollback" — this is the LLM's structured
  read of the ticket, not a verdict to apply blindly.

## Likely cause

Checkout/payment 500s reported this way are almost always one of:

- a field the checkout code expects (e.g. a promo code, a payment-method token) is missing or
  malformed in the request the payment provider or storefront sends, raising an unhandled
  `KeyError`/`AttributeError` server-side — this is the actual root cause in the worked
  `README.md` example (`"missing promo_code in order data"`);
- a recent deploy changed the checkout/payment service and introduced a regression — check
  whether the burst of reports lines up with a deploy timestamp;
- the payment provider itself is degraded or rejecting requests — check their status page before
  assuming the bug is first-party.

## Diagnosis

1. Pull up the triage result for one or more of the reports (`GET /bug-reports/{id}` plus
   `POST /bug-reports/{id}/triage`) and read `summary`/`reasoning` — the model has already read
   the stack trace and description and will usually name the proximate error (e.g. a missing key)
   even though it cannot see the actual code.
2. Check whether multiple reports share the same `external_id` pattern or arrived in the same
   narrow `occurred_at` window — a cluster of near-identical 500s across many users points at a
   regression or provider outage, not a one-off user error.
3. Cross-reference the deploy log / recent commits to the checkout or payment service against the
   first `occurred_at` timestamp in the cluster.
4. If the triage call itself fails (`502`), that is a separate failure mode — see the "Triage LLM
   transport failures" runbook; it does not mean the underlying checkout bug doesn't exist, only
   that triage couldn't classify it right now.

## Fix / Mitigation

- If it's a regression: roll back the offending deploy, or ship a fix for the specific missing/
  malformed field the stack trace identifies.
- If it's a provider-side outage: there is nothing to fix in this codebase; monitor the provider's
  status and keep the incident open until they recover.
- Treat `suggested_actions` as a first-pass checklist, not an automated response — the pipeline
  has no auth/ACL system yet and no automatic remediation; a human still decides whether to page,
  roll back, or wait.
- Once the fix ships, re-run triage on the next fresh report of the same symptom to confirm the
  model's severity assessment drops back down, as a rough sanity check that the underlying issue
  is actually resolved.
