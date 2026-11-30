# Handling GitGuardian Alerts

## Current Situation

GitGuardian is detecting "Generic Password" patterns in these files:
- `docker-compose.dev.yml`
- `.env.example`

**These are FALSE POSITIVES**. The detected credentials are:
- `voicekhata` (dev-only database password)
- `dev-only-insecure-secret-change-me` (dev-only APP_SECRET)

## Why These Are Safe

✅ **Intentionally Public** - These credentials are meant to be in the repository  
✅ **Dev-Only** - Only used for local development, never production  
✅ **Documented** - Marked with ⚠️ warnings throughout the codebase  
✅ **Localhost Binding** - Database only accessible on 127.0.0.1  
✅ **Overridable** - Developers can set their own via `.env` file  

See `SECURITY.md` for full details.

## How to Resolve in GitGuardian Dashboard

### Option 1: Mark as False Positive (Recommended)

For each alert:

1. Click on the alert
2. Click **"Skip this occurrence"** or **"Ignore"**
3. Select reason: **"Test credential"** or **"Known and accepted risk"**
4. Add comment: 
   ```
   Dev-only credential for local Docker Compose. 
   Uses environment variables with safe defaults.
   See SECURITY.md in repo.
   ```

### Option 2: Create a Global Ignore Rule

In GitGuardian dashboard:

1. Go to **Settings** → **Ignored Matches**
2. Click **"Add a new ignored match"**
3. For each secret:
   - **Secret**: `voicekhata` or `dev-only-insecure-secret-change-me`
   - **Scope**: This repository only
   - **Reason**: "Dev-only credential documented in SECURITY.md"

### Option 3: Repository-Level Exclusion

If you have admin access to GitGuardian:

1. Go to **Repository Settings**
2. Add paths to exclude:
   - `docker-compose.yml`
   - `docker-compose.dev.yml`
   - `.env.example`
   - `.env.dev.example`

## Why We Don't Remove These Files

❌ **Don't add to .gitignore** because:

1. `docker-compose.dev.yml` - Needed for team development workflow
2. `.env.example` - Template file that SHOULD be committed
3. These files need to be in version control for collaboration

✅ **Instead:**

1. Mark alerts as false positives in GitGuardian
2. The `.gitguardian.yaml` file should prevent future alerts
3. If running your own GitGuardian instance, configure exclusions there

## For Repository Maintainers

When reviewing PRs, you may see these GitGuardian alerts. Here's the standard response:

**Message to GitGuardian/Reviewers:**

> These are dev-only credentials with environment variable overrides. The actual values are:
> 
> - `voicekhata` - Dev database password (overridable via POSTGRES_PASSWORD env var)
> - `dev-only-insecure-secret-change-me` - Dev APP_SECRET (overridable via APP_SECRET env var)
> 
> Security measures in place:
> 1. ⚠️ warnings in all files
> 2. SECURITY.md documentation
> 3. Environment variable overrides available
> 4. Database bound to localhost only (dev compose)
> 5. Clear "dev-only" naming
> 
> These should be marked as false positives/known risks.

## Alternative: Pre-commit Hook

If your team wants to prevent accidentally committing real secrets, install the pre-commit hook:

```bash
# Install ggshield (GitGuardian's CLI)
pip install ggshield

# Configure pre-commit
cat > .pre-commit-config.yaml << EOF
repos:
  - repo: https://github.com/gitguardian/ggshield
    rev: v1.14.3
    hooks:
      - id: ggshield
        language_version: python3
        stages: [commit]
EOF

# Install the hook
pre-commit install
```

This will catch real secrets before they're committed, while still allowing the documented dev-only ones.

## Summary

**Do NOT modify the files or add them to .gitignore.**

**Instead:** Mark the GitGuardian alerts as false positives with the reasons documented here.

The repository's security model is correct and documented. The scanner just needs to be configured to recognize dev-only patterns.
