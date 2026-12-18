# Authentication and identity

## Development demo

`DEMO_AUTH_ENABLED=true` permits a `X-Demo-User` token only after username lookup in active `users_roles`. `/auth/demo/personas` lists the actual database personas, and the Streamlit UI displays a persistent demo warning. This mode is not production authentication.

## Production OIDC/JWT interface

Set `DEMO_AUTH_ENABLED=false`, `OIDC_ISSUER`, `OIDC_AUDIENCE`, and `OIDC_JWKS_URL`. Requests must use `Authorization: Bearer <JWT>`. The backend fetches the signing key from configured JWKS, verifies RS256/ES256 signature, expiry, issued-at, issuer, audience and subject, then resolves `sub` against active `users_roles.user_id`. Role, employee ID, and access tier always come from SQLite; token claims cannot directly set them. Missing config, invalid tokens, and unmapped subjects fail closed. No passwords are stored.

Before production, set the identity provider's immutable OIDC subject to the mapped `users_roles.user_id` value or add a reviewed subject mapping table. The OIDC integration is exercised with mocked JWKS/decode in tests, but not against a live provider in this demo.
