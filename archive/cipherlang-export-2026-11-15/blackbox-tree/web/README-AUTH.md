# README-AUTH — Google OAuth for Blackbox SaaS

## Setup
1. Google Cloud Console → create project.
2. APIs & Services → OAuth consent screen → External, scopes: `openid email profile https://www.googleapis.com/auth/drive.file` (minimal).
3. APIs & Services → Credentials → OAuth client (Web app) → authorized JavaScript origins + Redirect URI exactly as env.
4. APIs & Services → Library → Enable Google Drive API.
5. Copy `.env.example` → `.env`, fill secrets (never commit `.env`).
6. Run migrations (auto on startup, idempotent).
7. Test login: open `/login` → Sign in with Google.
8. Drive authorize: after identity, buckets called separately — never require Drive for local-only users.
9. Revoke: `/api/storage/drive/disconnect` deletes tokens server-side.
10. Rotate: change `SESSION_SECRET` (invalidates sessions), rotate `TOKEN_ENCRYPTION_KEY` (re-encrypt).
11. Troubleshooting: `NOT_CONFIGURED` → env missing; `invalid state` → cookie/state mismatch; `drive.file` errors → enable Drive API first.

## Env
`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `SESSION_SECRET`, `TOKEN_ENCRYPTION_KEY` (Fernet base64), `ENVIRONMENT=production` enforces all.
