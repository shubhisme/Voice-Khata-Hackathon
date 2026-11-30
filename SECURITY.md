# Security Notes

## Development Credentials

The Docker Compose files contain **intentionally simple** default credentials for local development:

### docker-compose.yml (Main)
- **Database**: `voicekhata:voicekhata` (port NOT published - only accessible within Docker network)
- **APP_SECRET**: `dev-only-insecure-secret-change-me`

These are **safe** because the database port is not exposed to the host.

### docker-compose.dev.yml (Dev Only)
- **Database**: Uses `${POSTGRES_USER:-voicekhata}` etc. with defaults
- Port **5432 IS published** to localhost for local web/worker development

⚠️ **More exposed than main compose**, but still acceptable for local dev because:

1. ✅ Only accessible on `localhost` (not network-exposed)
2. ✅ Uses environment variables (can override via `.env`)
3. ✅ Clearly documented with security warnings
4. ✅ Separate `.env.dev.example` shows how to change credentials

**To change dev credentials:**
```bash
# Copy the dev example
cp .env.dev.example .env

# Edit the file
nano .env

# Set your own credentials
POSTGRES_USER=mydevuser
POSTGRES_PASSWORD=mydevpassword
```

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
