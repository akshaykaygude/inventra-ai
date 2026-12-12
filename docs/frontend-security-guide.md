# Frontend security

Keep API access same origin and keep the Admin token in browser memory.
The runtime reads a public API path only. Avoid secrets in frontend
environment variables, screenshots or browser artifacts.

Keep source in both request parameters and query keys. React text
rendering escapes backend content. Uploads are bounded in the browser
and checked again by the backend. Downloads use a fixed safe filename
pattern. Consequential forms require explicit consent and submissions
that support idempotency retain their logical key while the form is open.

The stock, order, model activation and approval APIs make the authoritative
authorization and validation decisions. The frontend performs no optimistic
posting. Review history after an uncertain outcome before opening a new form.
