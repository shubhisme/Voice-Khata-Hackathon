# Security Notes

## Development Credentials

The `docker-compose.yml` and `docker-compose.dev.yml` files contain **intentionally insecure** hardcoded credentials for local development:

- **Database**: `voicekhata:voicekhata`
- **APP_SECRET**: `dev-only-insecure-secret-change-me`

These are **safe for local development** because:

1. ✅ The database port is **not published** in the main compose file (only accessible within Docker's internal network)
2. ✅ They are clearly marked as insecure with warning comments
3. ✅ The README and .env.example document that these must be changed for production
4. ✅ They are explicitly listed in `.gitguardian.yaml` as dev-only

## Production Deployment

**⚠️ NEVER use these credentials in production!**

For production:

1. Set strong random values in your `.env` file or environment:
   ```bash
   DATABASE_URL=postgresql+psycopg://prod_user:STRONG_RANDOM_PASSWORD@prod_host:5432/prod_db
   APP_SECRET=GENERATE_A_LONG_RANDOM_SECRET_AT_LEAST_32_CHARS
   ```

2. Use secrets management (AWS Secrets Manager, HashiCorp Vault, etc.)

3. Never commit production credentials to git

4. Rotate credentials regularly

## Generating Secure Secrets

```bash
# Generate a secure APP_SECRET (Python)
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Generate a secure password (OpenSSL)
openssl rand -base64 32
```

## GitGuardian False Positives

GitGuardian may flag the dev credentials in this repo. This is expected and **these are false positives** for the following reasons:

- Credentials are documented as dev-only
- Database is not exposed outside Docker network
- `.gitguardian.yaml` explicitly excludes these patterns
- Security warnings are prominent in code comments

If you're a contributor and GitGuardian flags these, you can safely mark them as "Known and accepted risk" or "Test credential" in the GitGuardian dashboard.

## Reporting Security Issues

If you discover a security vulnerability, please email [security contact] rather than opening a public issue.
