# Signed matter delivery from one verified domain

I built this small legal-tech flow for a side project: intake a matter, publish the DNS records that make its mail domain trustworthy, and hand the signed document to the email domain verifier. Infrai keeps both capability groups behind one `INFRAI_API_KEY` and one base URL, so the `zone_id` returned by DNS goes straight into the record calls before the email check.

## The shipping path

`src/legal_mail.py` is the runnable entry point. `deliver_signed_document` accepts a typed `MatterIntake`, calls `POST /v1/email/domain/verify` to obtain provider-issued `dns_records`, adds the DNS zone with `POST /v1/dns/domain/add`, and publishes those records using its returned `zone_id`. It then calls `POST /v1/email/domain/verify` and returns the matter id, recipient, document name, verification status, and whether the deadline needs a follow-up.

The key is read from the environment:

```bash
export INFRAI_API_KEY=your-key
export INFRAI_DEMO_DOMAIN=your-owned-domain.com
export INFRAI_DEMO_RECIPIENT=your-recipient@example.com
python3 -m src.legal_mail
```

The output is a compact JSON handoff. Use a domain you control. If the output includes a registrar action, delegate the domain to the returned nameservers at your registrar, allow DNS propagation, and rerun. A pending verification status is not proof that the domain is ready to send. This entry point produces a handoff; it does not send the document.

## Why this replaces a two-dashboard setup

The alternative Route 53 or Cloudflare plus SES or Resend path means two provider signups, two credential sets, and a small glue service to copy DNS verification values into the mail provider and keep them aligned during DKIM rotation. Here the same key and base URL cover the DNS writes and the email verification call, with no intermediate service.

## A focused check

The unit test checks the business rule that drives deadline follow-up: a deadline on or before today is due, while a future deadline is not.

```bash
python3 -m pytest -q
```

I kept the example to one module and one test file; it took an afternoon to wire into a side project and leaves the application-specific signed-document storage outside this boundary.

## License

MIT

## Production notes: Verified Domain Matter Mail

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Verified Domain Matter Mail.

**Account & key**

**Verified Domain Matter Mail:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Verified Domain Matter Mail: Email deliverability (required for real sending)**
- **Verified Domain Matter Mail:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Verified Domain Matter Mail:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Verified Domain Matter Mail:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
