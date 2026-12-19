# FoodOnline — Render Deployment Handover and Progress Tracker

**Single source of truth for any agent picking this up.** Read Part A (status) first, then Part B (the original spec). Update Part A after every working session. Never put secrets in this file.

**Repo:** https://github.com/kr-aditya18/foodonline (Render deploys from branch `render-deploy`; `main` is kept free for a later AWS deployment)
**Required public URL:** https://foodonline.online
**Budget:** ₹0, free tiers only
**Last updated:** 2026-12-19

---

# PART A — PROGRESS TRACKER

## A.1 Where we are (one paragraph)

Code changes are finished and pushed to `main`; the Render deployment is wired to its own branch `render-deploy` so `main` can be used for AWS later without touching the live Render link. CI is green (3 GitHub Actions jobs, 21 tests against a real PostGIS database, dependency scan clean, Docker image builds in CI). **Nothing is deployed yet.** The remaining work is all account/dashboard setup that needs the user: Neon, Cloudflare R2, Brevo, Render, DNS, UptimeRobot. Then a smoke test on the live domain.

## A.2 Status legend

`[x]` done and verified | `[~]` done but only tested with mocks / not verified on real service | `[ ]` not started | `[!]` blocked or needs user action

## A.3 Phase tracker (maps to the phases in Part B)

| Phase | Item | Status | Notes |
|---|---|---|---|
| 1 | Repo recovered, audited | [x] | Work was done on `main`; old EC2 workflow removed |
| 1 | Env var inventory | [x] | Final list is in A.5 |
| 1 | Security audit fixes | [x] | See A.4 |
| 2 | GeoDjango libs in Docker | [x] | GEOS 3.13.1, GDAL 3.10.3 load inside the CI-built image |
| 2 | Dependency upgrades | [x] | Django 6.0.11, Pillow 13, Gunicorn 23, others; vulnerability scan clean |
| 3 | Neon project created | [ ] | **User action** (A.6 step 1) |
| 3 | PostGIS enabled on Neon | [ ] | `CREATE EXTENSION postgis;` |
| 3 | Production migrations | [ ] | Run by `start.sh` on first deploy; needs approval |
| 3 | DB size recorded / backup procedure | [ ] | Phase 12 |
| 4 | R2 storage code | [x] | Private bucket, signed URLs (1 hour); app refuses to start if R2 unset |
| 4 | R2 bucket + scoped token created | [ ] | **User action** (A.6 step 2) |
| 4 | R2 verified against real service | [~] | Only mocked so far |
| 5 | Production settings | [x] | Hosts, HTTPS redirect, secure cookies, `DATABASE_URL`; HSTS deliberately OFF until HTTPS confirmed |
| 5 | `/health/` endpoint | [x] | Works regardless of Host header |
| 6 | Dockerfile (non-root) | [x] | Builds in CI |
| 6 | `start.sh` | [x] | migrate, then 1 Gunicorn worker; admin only if `BOOTSTRAP_ADMIN=true` |
| 6 | `render.yaml` | [~] | Written, never used by Render yet |
| 7 | Brevo HTTPS email backend | [~] | Code done, mocked only. Render blocks SMTP |
| 7 | Brevo API key + verified sender | [ ] | **User action** (A.6 step 3) |
| 7 | Razorpay test keys, PayPal sandbox keys in Render | [ ] | **User action** |
| 7 | New Django SECRET_KEY generated | [ ] | Generate and put in Render env |
| 8 | Test suite | [x] | 21 tests pass locally and on GitHub with PostGIS |
| 9 | GitHub Actions CI | [x] | All jobs pass on latest commit |
| 9 | Deploy job + `RENDER_DEPLOY_HOOK` secret | [ ] | Deploy job runs only on pushes to `render-deploy` and skips itself until the secret exists |
| 10 | Render service created | [ ] | **User action** (A.6 step 4); Auto-Deploy must be OFF |
| 10 | First deployment + health check | [ ] | Needs approval |
| 11 | Custom domain + DNS + TLS | [ ] | Use exact records Render shows; don't touch MX/SPF/DKIM |
| 11 | www to apex redirect | [ ] | |
| 12 | UptimeRobot monitor on `/health/` | [ ] | 5-minute interval |
| 12 | Backup + restore test | [ ] | |
| 13 | Full smoke test on foodonline.online | [ ] | Where mocked integrations get tested for real |
| 14 | SEO, README, portfolio text | [ ] | After site is stable |

## A.4 What was changed in code (already on `main`)

- **Cleanup:** removed old EC2 deploy workflow, AWS and Cloudinary code, Windows GDAL file, `datadump.json`.
- **Media:** old storage settings were silently ignored on Django 6 (uploads would vanish on restart). Now private Cloudflare R2 with expiring signed URLs.
- **Settings:** `foodonline.online` and `www` allowed, HTTPS redirect, secure cookies, Neon via one `DATABASE_URL`.
- **Email:** Brevo web API (activation and password reset).
- **Payments:** Razorpay checks amount, currency and order match, rejects repeated payments. PayPal charges in USD converted at `INR_PER_USD` (default 88) and checks captured amount. Fixed order-view hole (any logged-in user could view another's order). Removed CSRF exemption.
- **Startup:** `start.sh` described above.
- **Health:** `/health/`.
- **Commits** are under the user's name (`kr-aditya18`), no Claude co-author line.

## A.5 Environment variables (verified from code, 2026-12-19)

Source of truth: `foodonline/foodonline_main/settings_render.py` and `render.yaml`. Settings module in production: `foodonline_main.settings_render`.

| Variable | Required | Where it comes from |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | yes | preset in render.yaml |
| `SECRET_KEY` | yes | Render generates it (`generateValue`) |
| `CANONICAL_HOST` | yes | preset `foodonline.online` |
| `DATABASE_URL` | yes | Neon connection string (secret, enter in Render) |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | yes (app refuses to start without) | Cloudflare R2 (secret) |
| `R2_BUCKET_NAME` | yes | preset `foodonline-media` |
| `BREVO_API_KEY` | yes for emails | Brevo (secret) |
| `DEFAULT_FROM_EMAIL` | yes | verified Brevo sender, e.g. `FoodOnline <you@domain>` |
| `PAYPAL_MODE` | yes | preset `sandbox` |
| `PAYPAL_CLIENT_ID`, `PAYPAL_SECRET` | for PayPal | PayPal sandbox app (secret) |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | for Razorpay | Razorpay test keys (secret) |
| `INR_PER_USD` | no | preset `88` |
| `OPENROUTER_API_KEY`, `GROQ_API_KEY` | optional | AI assistant; site works without them |
| `ADMIN_EMAIL` | yes | admin notification address |
| `BOOTSTRAP_ADMIN` | yes | `false` normally; `true` for first deploy only |
| `DJANGO_SUPERUSER_EMAIL`, `_USERNAME`, `_PASSWORD`, `_FIRST_NAME`, `_LAST_NAME` | only while bootstrapping | enter in Render, remove after |
| `HSTS_SECONDS` | no | `0` until HTTPS verified, then `31536000` |

Secrets go only into Render env vars or GitHub Actions Secrets (`RENDER_DEPLOY_HOOK`). Never in chat, never in git.

## A.6 What's left, in order (each step needs user approval)

1. **Neon:** free project, Singapore if available, run `CREATE EXTENSION postgis;`, keep the pooled connection string private.
2. **Cloudflare R2:** private bucket `foodonline-media`, API token scoped to that bucket only.
3. **Brevo:** API key, verify a sender address on foodonline.online.
4. **Render:** create web service from the repo blueprint (Docker, Free, health path `/health/`, Auto-Deploy OFF), enter secrets in the dashboard. Create the deploy hook and store it as GitHub secret `RENDER_DEPLOY_HOOK`.
5. **First deploy**, check logs, then set `BOOTSTRAP_ADMIN` back to false.
6. **Domain:** add `foodonline.online` and `www` in Render, add the DNS records Render shows, wait for TLS, verify redirects. Then consider enabling HSTS.
7. **UptimeRobot** on `https://foodonline.online/health/`.
8. **Smoke test** (Phase 13): auth, multi-vendor cart and checkout, Razorpay and PayPal sandbox, AI assistant, nearby-restaurant search, media upload surviving a redeploy, private licence images not public, activation and reset emails.
9. **Backups:** export procedure plus a tested restore.
10. **SEO, README, portfolio text.**

## A.7 Known issues and open questions

- User's admin password hash and email are in git history (old `datadump.json`). **User must change that password.** Consider whether history needs rewriting.
- Nearby-restaurant search not checked for real PostGIS use (only one query in code uses it).
- R2, Brevo, PayPal, Razorpay untested against real services.
- `render.yaml` never exercised by Render.
- Render Free spins down after 15 min and has 750 hours/month; UptimeRobot keeping it warm uses nearly all of that. Not a production uptime guarantee.
- Docker could not be run in the previous agent's environment; GitHub CI built it.

## A.8 Rules for the next agent

- Don't re-audit what's marked `[x]`. Start at the first unchecked item.
- Never ask for secrets in chat. Tell the user where to enter them.
- Don't change DNS, run production migrations, or create paid resources without explicit approval.
- Update the tracker table and A.1 before ending a session.

## A.9 Session log

| Date | What happened |
|---|---|
| (earlier chat) | Repo audit, all code changes, CI green, pushed to `main`. Chat hit its limit. |
| 2026-12-19 | Created this handover/tracker file. GitHub linked, repo cloned, env var list verified from code, `.env-sample` refreshed (was stale: Cloudinary and Brevo SMTP). Committed as docs/HANDOVER.md. |
| 2026-12-19 (new chat) | Re-audited from 25e09ae. Found and fixed: render.yaml and CI deploy job pointed at `main` (now `render-deploy`); workflow read secret `RENDER_DEPLOY_HOOK_URL` but setup guide said `RENDER_DEPLOY_HOOK` (workflow now uses `RENDER_DEPLOY_HOOK`); OpenRouter referer fell back to an onrender.com URL (now `SITE_URL`). `cloudinary` stays in requirements.txt because old migrations import it. |
| 2026-12-19 (push) | Pushed branch `render-deploy` (0874056). CI green: tests and Docker build pass; deploy job skipped (no `RENDER_DEPLOY_HOOK` secret yet). Next: user finishes Neon, R2, Brevo, then Render Blueprint on branch `render-deploy`. |

---

# PART B — ORIGINAL SPEC (full text, as pasted by the user)

Everything below is the original handover prompt. Part A above overrides it where they differ on status.

---

# FoodOnline — Render Deployment Handover for Claude

**Project:** FoodOnline — Multi-vendor Food Delivery Platform  
**Repository:** https://github.com/kr-aditya18/foodonline  
**Required public URL:** https://foodonline.online  
**Hosting budget:** ₹0 — free services only  
**Deployment platform:** Render Free  
**Primary objective:** Deploy a working, publicly accessible application with persistent PostgreSQL/PostGIS data, persistent media storage, custom-domain HTTPS, automated tests and controlled CI/CD.

---

# 0. Instructions to the Coding Agent

You are acting as a senior Django, Docker, cloud deployment and DevOps engineer.

Your task is to inspect, prepare, deploy and validate FoodOnline on Render's free plan.

This is an existing application, not a greenfield project. Preserve its existing functionality and architecture wherever possible.

## 0.1 Non-negotiable requirements

1. The final public website must use `https://foodonline.online`.
2. Do not use a different domain as the final public URL.
3. Redirect `www.foodonline.online` to `foodonline.online`.
4. Use only free services and free-tier allowances. Do not create paid resources or subscriptions.
5. The application must use PostgreSQL with PostGIS because it uses GeoDjango.
6. Uploaded media must survive application restarts and redeployments. Never depend on Render's ephemeral filesystem for permanent uploads.
7. Use Docker.
8. Use Gunicorn as the Django application server.
9. Use Render's built-in reverse proxy and managed TLS. Do not install Nginx unnecessarily inside the application container.
10. Use GitHub Actions for automated tests and deployment gating.
11. A deployment must not be triggered when required tests fail.
12. Do not expose credentials, API keys, database URLs or deploy-hook URLs.
13. Do not remove existing application features just to make deployment easier.
14. Do not claim the application is production-ready until the acceptance tests pass.
15. Do not silently introduce a paid service when a free quota is exceeded.

## 0.2 Work style

Work in phases. Every phase has:
- Tasks
- Subtasks
- Expected changes
- Validation commands
- Acceptance criteria
- Completion report

Do not proceed blindly.

First inspect the repository and report the actual state. Do not assume that previous documentation or old deployment files are correct.

If a configuration is ambiguous, inspect its implementation before changing it.

If an external dashboard action requires the user, provide exact instructions and wait for the user to complete it.

Do not ask for passwords or API keys in chat. Tell the user where to enter them securely.

Do not deploy, change DNS, delete database resources or overwrite existing production data without explicit approval.

---

# 1. Project Context and Existing Application

FoodOnline is a Django-based multi-vendor food delivery platform.

The existing project includes:

- Customer, Vendor and Admin roles.
- Custom email authentication and account activation.
- Vendor registration and approval.
- Restaurant listings and food menus.
- Multi-vendor cart.
- A single checkout flow that handles orders associated with multiple vendors.
- Razorpay integration.
- PayPal integration.
- Customer and vendor dashboards.
- Order management.
- Location-aware restaurant discovery.
- GeoDjango/PostGIS-related functionality.
- AI assistant for guest, customer and vendor roles.
- OpenRouter integration and fallback logic.
- Database-backed rate limiting/token-bucket logic.
- Email notifications.
- Image and media uploads.
- Bootstrap-based frontend.

Do not claim that all these features work in production merely because the code exists. Test each important flow.

## 1.1 Important application distinctions

- Do not describe multi-vendor checkout as automatic payment splitting unless the actual implementation supports that.
- Do not assume all nearby-restaurant features use PostGIS. Inspect the actual queries and distance calculations.
- Do not assume order status is real-time.
- Do not assume the AI fallback providers are all active.
- Do not expose vendor verification documents or licence images publicly.

---

# 2. Target Deployment Architecture

Use the following architecture unless the repository audit reveals a blocking incompatibility.

```text
                    Visitors / Recruiters
                            |
                            v
                 https://foodonline.online
                            |
                            v
                  DNS at Domain Provider
                            |
                            v
                   Render Edge / Proxy
                   HTTPS + Managed TLS
                            |
                            v
                  Render Free Web Service
                         Docker
                            |
                         Gunicorn
                            |
                      Django App
                     /          \
                    /            \
                   v              v
          Neon PostgreSQL      Cloudflare R2
             + PostGIS          Media Storage
                   |
                   v
           Persistent relational data


GitHub Repository
       |
       v
GitHub Actions
       |
       v
Automated Tests / Django Checks
       |
       v
Build and deployment gate
       |
       v
Render Deploy Hook
       |
       v
New application deployment


UptimeRobot
       |
       v
https://foodonline.online/health/
```

## 2.1 Components

| Component | Service | Intended usage |
|---|---|---|
| Web hosting | Render Free | Django application |
| Runtime | Docker | Containerized application |
| Application server | Gunicorn | WSGI server |
| Database | Neon Free | PostgreSQL and PostGIS |
| Media | Cloudflare R2 | Uploaded files and images |
| Static files | WhiteNoise | Django static assets |
| CI/CD | GitHub Actions | Tests and deployment gating |
| Monitoring | UptimeRobot Free | External availability checks |
| Domain | Existing domain | foodonline.online |
| TLS | Render-managed TLS | HTTPS |
| Source | GitHub | Version control |

No paid services are permitted.

## 2.2 Important free-tier limitations

Render Free:
- Spins down after 15 minutes without inbound traffic.
- Takes approximately one minute to wake up.
- Has 750 free instance-hours per workspace per calendar month.
- Has an ephemeral filesystem.
- Does not support persistent disks on free web services.
- Does not provide SSH or dashboard shell access to free web services.
- Blocks outbound SMTP on ports 25, 465 and 587.
- Can restart free services.
- Does not guarantee production uptime.

Neon Free:
- Has limited database storage, compute hours and network transfer.
- Supports PostGIS.
- Can scale compute to zero after inactivity.
- Must be monitored for quota exhaustion.

Cloudflare R2:
- Has free storage and request allowances.
- Has no unlimited storage.
- Must be monitored for usage.

UptimeRobot:
- Can send regular HTTP requests to keep Render from reaching its inactivity timeout.
- Does not guarantee that Render will never restart or suspend the service.
- Does not guarantee that the database is always warm.
- Must not be treated as a substitute for a paid uptime SLA.

Do not represent this setup as guaranteed 24/7 production hosting.

---

# PHASE 1 — Repository Recovery and Full Audit

## Part 1.1 — Recover the repository

The developer deleted the local project directory but pushed the latest code to GitHub before deleting it.

Use the existing repository:

`https://github.com/kr-aditya18/foodonline`

Instructions:

1. Clone the latest repository.
2. Inspect the default branch.
3. Record the latest commit SHA.
4. Check whether the working tree is clean.
5. List all branches.
6. Check for uncommitted or untracked changes.
7. Confirm that the expected Django project files are present.

Example:

```bash
git clone https://github.com/kr-aditya18/foodonline.git
cd foodonline
git status
git branch -a
git log -1 --oneline
```

Do not assume `main` is the correct deployment branch until verified.

## Part 1.2 — Repository structure audit

Inspect:

- Django project structure.
- `manage.py`.
- Settings modules.
- WSGI configuration.
- URL configuration.
- Installed applications.
- Middleware.
- Requirements files.
- Dockerfile.
- Startup scripts.
- Existing Render Blueprint.
- Environment sample.
- Static and media configuration.
- Database models.
- GeoDjango dependencies.
- Email backend.
- Payment integrations.
- AI integrations.
- Existing tests.
- Existing GitHub Actions workflows.
- `.gitignore`.
- README deployment instructions.

Produce a repository inventory.

## Part 1.3 — Existing deployment configuration audit

Inspect these files if present:

- `Dockerfile`
- `render.yaml`
- `start.sh`
- `requirements.txt`
- `.env-sample`
- `.gitignore`
- Production settings
- Build settings
- GitHub workflow YAML files

Do not blindly replace existing files.

Identify which configurations are already correct and which need modification.

## Part 1.4 — Environment variable inventory

Read `.env-sample` and search the entire codebase for:

- `os.getenv`
- `os.environ`
- `env()`
- Settings references to external API keys
- Database connection variables
- Email credentials
- Payment credentials
- Cloud storage credentials
- Django security variables

Produce an environment-variable matrix:

| Variable | Purpose | Required? | Source | Needs regeneration? | Render configuration |
|---|---|---|---|---|---|

Classify variables into:

1. Django security.
2. Database.
3. Email.
4. Payments.
5. AI.
6. Media storage.
7. Admin bootstrap.
8. Deployment/platform.

Do not invent variables that the code does not use.

Do not regenerate provider keys unnecessarily.

If a credential was exposed in Git history, public logs or an insecure environment, recommend revoking and replacing it.

Never print secret values in reports.

## Part 1.5 — Security audit

Inspect for:

- Hardcoded passwords.
- Exposed API credentials.
- Committed `.env` files.
- Exposed demo credentials or password hashes.
- `DEBUG=True`.
- Unsafe `ALLOWED_HOSTS`.
- Unsafe CSRF configuration.
- Missing secure cookie configuration.
- Incorrect proxy HTTPS handling.
- CSRF exemptions.
- Insecure file uploads.
- SSRF through image URL handling.
- IDOR in customer/vendor order access.
- Vendor ownership checks.
- Payment signature validation.
- Payment amount and currency validation.
- Insecure PayPal verification.
- Insecure password reset or activation logic.
- Unprotected licence images.
- Unsafe forwarded IP trust.
- Missing request validation.

Do not make broad security changes without understanding existing business logic.

### Phase 1 acceptance criteria

- [ ] Repository cloned.
- [ ] Correct branch identified.
- [ ] Latest commit recorded.
- [ ] Docker and Render files inspected.
- [ ] Environment variable inventory completed.
- [ ] Security findings documented.
- [ ] Deployment blockers identified.
- [ ] No production resources modified.

Submit a concise audit report before moving to Phase 2.

---

# PHASE 2 — Local Environment and Deployment Readiness

## Part 2.1 — Python and dependency compatibility

The project uses Django 6 and Python 3.12 in the existing deployment configuration. Verify the actual installed and pinned versions.

Inspect all dependencies.

Pay particular attention to:

- GDAL.
- GEOS.
- PROJ.
- psycopg / psycopg2.
- Pillow.
- GeoDjango.
- PostgreSQL adapters.
- Cloud storage libraries.
- WhiteNoise.
- Gunicorn.

Do not add unnecessary packages.

Do not use a Windows-only GDAL wheel in a Linux deployment.

If a package requires native system libraries, install the correct Linux packages in the Docker image.

## Part 2.2 — GeoDjango compatibility

Verify that the Docker runtime contains the required native libraries.

Check:

```bash
python -c "from django.contrib.gis.geos import GEOSGeometry; print('GEOS OK')"
```

Inspect the GDAL and PROJ runtime dependencies.

Do not assume that a normal PostgreSQL driver is sufficient for GeoDjango.

## Part 2.3 — Database compatibility

The final database must be PostgreSQL with PostGIS.

Before deployment, confirm:

- PostgreSQL connection works.
- PostGIS extension is available.
- Django migrations are compatible.
- GeoDjango fields can be created.
- Spatial queries execute.
- SSL database connections work.

Do not run migrations against an unknown or unrelated database.

### Phase 2 acceptance criteria

- [ ] Dependency compatibility checked.
- [ ] Linux native libraries identified.
- [ ] GeoDjango imports work.
- [ ] Database connection strategy documented.
- [ ] PostGIS compatibility verified.

---

# PHASE 3 — Neon PostgreSQL Setup

## Part 3.1 — Create the database

Use Neon Free.

Create one PostgreSQL project dedicated to FoodOnline.

Choose a region geographically close to the Render service region where possible.

Do not create multiple database projects without justification.

## Part 3.2 — Enable PostGIS

Connect to the database and verify:

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
SELECT PostGIS_Full_Version();
```

If the extension is already enabled, verify rather than repeatedly changing database state.

## Part 3.3 — Database connection

Obtain the Neon connection string securely.

Prefer the provider's pooled connection string if compatible with the project's PostgreSQL driver and deployment pattern.

Configure SSL as required by Neon.

Do not put database credentials in source code.

Do not commit the connection string.

## Part 3.4 — Django database configuration

Review the current settings.

Use a single authoritative database configuration.

Avoid maintaining several conflicting database configuration paths.

Verify:

- Connection hostname.
- Database name.
- Username.
- Password.
- Port.
- SSL mode.
- Connection timeout.
- Connection reuse settings.
- PostGIS database engine.

Use the appropriate GeoDjango backend:

`django.contrib.gis.db.backends.postgis`

## Part 3.5 — Migrations

Before running production migrations:

1. Inspect all migration files.
2. Check migration consistency.
3. Run `makemigrations --check --dry-run`.
4. Run migration checks against a disposable test database if possible.
5. Back up the database before future destructive migrations.
6. Apply migrations once through a controlled deployment step.

Do not create a superuser on every web-service startup.

Use an explicit one-time administrative bootstrap procedure.

## Part 3.6 — Database capacity management

Neon Free is not an unlimited database.

Measure the initial database size.

Record:
- Database size.
- Number of tables.
- Largest tables.
- Index size.
- Expected media separation.
- Monthly data growth.
- Monthly compute usage.
- Network egress.

Uploaded images must not be stored as binary database fields unless the application explicitly requires it.

Create a database backup/export procedure.

Do not promise that the free database will support unlimited traffic or unlimited data growth.

### Phase 3 acceptance criteria

- [ ] Neon project created.
- [ ] PostGIS enabled.
- [ ] SSL connection verified.
- [ ] Django connects successfully.
- [ ] Migrations pass.
- [ ] Database size recorded.
- [ ] Backup procedure documented.

---

# PHASE 4 — Cloudflare R2 Media Storage

## Part 4.1 — Create the R2 bucket

Create a dedicated bucket for FoodOnline.

Use a clear name such as:

`foodonline-media`

Keep the bucket private by default.

Create credentials with the minimum required permissions.

Never use account-wide credentials if scoped credentials are available.

## Part 4.2 — Configure Django storage

Inspect the current media storage implementation.

The existing application has used Cloudinary in its Render configuration. Determine exactly how media uploads are currently handled before replacing it.

Migrate to R2 only after understanding:

- Upload handling.
- Model ImageField/FileField usage.
- Image URLs.
- Existing media references.
- Private vendor licence files.
- Static files.
- User profile images.
- Restaurant images.
- Menu images.

Use the Django storage configuration appropriate to the installed Django version.

Do not mix static and media storage responsibilities.

## Part 4.3 — Storage separation

Static files:
- Serve using WhiteNoise.
- Collect using `collectstatic`.
- Do not upload static files to R2 unless a clear requirement exists.

Public media:
- Restaurant images.
- Food/menu images.
- Public profile images, where intended.

Private media:
- Vendor verification documents.
- Licence images.
- Sensitive uploaded documents.

Private media must not become publicly accessible through predictable URLs.

Use authenticated views or short-lived signed access URLs where appropriate.

## Part 4.4 — Validate storage

Test:

1. Upload restaurant image.
2. Upload menu image.
3. Upload profile image.
4. Retrieve uploaded image.
5. Restart application.
6. Redeploy application.
7. Confirm images remain accessible.
8. Confirm private documents cannot be accessed anonymously.

### Phase 4 acceptance criteria

- [ ] R2 bucket created.
- [ ] Credentials configured securely.
- [ ] Django media storage configured.
- [ ] Public media upload works.
- [ ] Private media access protected.
- [ ] Media survives redeployment.

---

# PHASE 5 — Django Production Configuration

## Part 5.1 — Settings review

Use the existing production settings module if it is correct.

Do not create another production settings file without need.

Review:

- `DEBUG=False`.
- `SECRET_KEY`.
- `ALLOWED_HOSTS`.
- `CSRF_TRUSTED_ORIGINS`.
- Database.
- Static files.
- Media files.
- Email.
- Payments.
- AI.
- Logging.
- Timezone.
- Security middleware.

## Part 5.2 — Domain configuration

The final canonical host is:

`foodonline.online`

Also configure:

`www.foodonline.online`

The preferred behaviour is:

- `https://foodonline.online` serves the application.
- `https://www.foodonline.online` redirects to `https://foodonline.online`.
- HTTP redirects to HTTPS.
- Internal absolute URLs use the canonical domain.

Do not use an `onrender.com` address in emails, canonical metadata or application-generated public links after the custom domain is verified.

Render will still retain its platform-provided hostname; this is normal.

## Part 5.3 — Django HTTPS and proxy configuration

Render terminates external HTTPS at its edge and forwards traffic to the application.

Configure Django to recognize the trusted forwarded HTTPS scheme.

Review:

- `SECURE_PROXY_SSL_HEADER`.
- `SECURE_SSL_REDIRECT`.
- Secure session cookies.
- Secure CSRF cookies.
- CSRF trusted origins.
- Host validation.
- HSTS after HTTPS is verified.

Do not blindly enable HSTS before confirming the domain and certificate.

Do not trust arbitrary forwarded headers from untrusted clients.

## Part 5.4 — Health endpoint

Create or validate a lightweight endpoint:

`/health/`

It should:
- Return HTTP 200 when the application is ready.
- Avoid expensive AI requests.
- Avoid unnecessary database operations.
- Avoid leaking secrets or infrastructure details.
- Return a simple response.

If a database check is included, make it lightweight and handle failure correctly.

Configure Render's health-check path to `/health/`.

## Part 5.5 — Static files

Use WhiteNoise if compatible with the existing project.

Ensure:

- `STATIC_ROOT` is correct.
- Static files are collected during build or controlled deployment.
- Compression and manifest storage are configured correctly.
- `collectstatic` does not unexpectedly overwrite user media.

### Phase 5 acceptance criteria

- [ ] Production settings verified.
- [ ] HTTPS proxy configuration correct.
- [ ] Host and CSRF configuration correct.
- [ ] Static files collected.
- [ ] Health endpoint works.
- [ ] No production secrets committed.

---

# PHASE 6 — Docker and Render Configuration

## Part 6.1 — Dockerfile review

Inspect the existing Dockerfile.

Preserve it if it is correct; modify only necessary parts.

The image should:

- Use a supported Python base image.
- Install required GeoDjango system dependencies.
- Install pinned Python requirements.
- Use a non-root application user where practical.
- Avoid copying `.env` files.
- Avoid embedding credentials.
- Avoid installing unnecessary development packages.
- Use an efficient build layer order.
- Expose or bind to the Render-provided port.

The application must listen on:

`0.0.0.0:$PORT`

Do not hardcode a local-only port.

## Part 6.2 — Gunicorn

Inspect the current Gunicorn command.

Render Free has 512 MB RAM, so start conservatively.

Use one worker initially and tune only after memory measurements.

Set reasonable:
- Worker timeout.
- Graceful timeout.
- Logging to stdout/stderr.
- Bind address.
- Port.

Do not add excessive workers to a small instance.

## Part 6.3 — Startup script

Inspect the existing `start.sh`.

The startup process must not:
- Create a superuser on every restart.
- Run unsafe destructive commands.
- Depend on local uploaded files.
- Hide migration errors.
- Start multiple competing application servers.

Use a controlled migration strategy.

If migrations run during deployment, ensure the process is safe and documented.

## Part 6.4 — Render Blueprint

Create or revise `render.yaml` only after auditing the existing file.

It should describe the intended free web service, including:

- Service name.
- Repository.
- Branch.
- Docker runtime.
- Free plan.
- Region.
- Health-check path.
- Environment variable declarations.
- Secret references where supported.
- Build/deploy behaviour.

Do not put actual secret values in `render.yaml`.

Do not configure a paid database or paid disk.

Do not add an unnecessary Render Postgres database.

Use a manually provisioned Neon database if the Blueprint cannot safely manage it.

## Part 6.5 — Nginx decision

Do not install Nginx inside the Render application container.

Render already supplies the public reverse proxy and TLS termination.

Installing Nginx would add memory and configuration overhead without solving a real deployment problem.

### Phase 6 acceptance criteria

- [ ] Docker build succeeds locally.
- [ ] Container starts locally.
- [ ] Application listens on `$PORT`.
- [ ] GeoDjango libraries work inside the container.
- [ ] Startup process is safe.
- [ ] Render Blueprint contains no secrets.
- [ ] No unnecessary Nginx layer.

---

# PHASE 7 — Environment Variables and Secrets

## Part 7.1 — Final secret inventory

After repository audit and code changes, produce the exact final list of environment variables.

Do not rely only on `.env-sample`; search the application for actual references.

For each variable, explain:

- What it does.
- Whether required.
- Where to obtain it.
- Whether to regenerate.
- Whether it belongs in Render or GitHub Actions.
- Whether it is sensitive.

## Part 7.2 — Django

Expected categories include:

- `SECRET_KEY`
- `DEBUG`
- `ALLOWED_HOSTS`
- `CSRF_TRUSTED_ORIGINS`
- `DJANGO_SETTINGS_MODULE`
- `DATABASE_URL` or the actual database variables used by the code.

Generate a new Django secret key.

Do not use a sample secret.

## Part 7.3 — Database

Use the actual connection variable format implemented in the project.

Do not simultaneously configure a database URL and separate database fields unless the code explicitly supports that.

## Part 7.4 — R2

Use the credentials and endpoint provided by Cloudflare.

Configure only the required variables, such as:
- Account ID.
- Access key ID.
- Secret access key.
- Bucket name.
- Endpoint.
- Public media base URL, if applicable.

Use the exact names required by the chosen storage backend.

## Part 7.5 — Email

Render Free blocks outbound SMTP on ports 25, 465 and 587.

Do not rely on Brevo SMTP.

If the application currently uses SMTP, implement a Brevo HTTPS API email backend or another compatible HTTPS email provider.

Preserve account activation and password reset behaviour.

Test real email delivery only with an authorized sender.

## Part 7.6 — Payments

Use Razorpay test credentials and PayPal sandbox credentials.

Do not configure live payment credentials for this portfolio deployment.

Verify signatures, amounts and currency server-side.

## Part 7.7 — AI

Use only provider credentials that the existing application actually requires.

Avoid unnecessary paid API dependencies.

Implement graceful failure if the AI provider is unavailable or its quota is exhausted.

## Part 7.8 — Admin bootstrap

Configure the admin bootstrap variables securely.

Do not create a superuser automatically on every application start.

Provide a safe one-time procedure.

## Part 7.9 — Secret handling

- Never commit `.env`.
- Never print secrets in CI logs.
- Never put credentials in Docker build arguments.
- Never embed secrets in the image.
- Never expose secrets in error responses.
- Never paste secrets into Claude prompts or chat.
- Store deployment credentials in GitHub Actions Secrets.
- Store application runtime credentials in Render environment variables.

### Phase 7 acceptance criteria

- [ ] Final environment matrix produced.
- [ ] New Django secret generated.
- [ ] Database credentials configured.
- [ ] R2 credentials configured.
- [ ] Email API configured.
- [ ] Payment sandbox credentials configured.
- [ ] AI credentials configured only if needed.
- [ ] Admin bootstrap secured.

---

# PHASE 8 — Testing Before Deployment

## Part 8.1 — Existing test audit

Find all existing tests.

Identify:
- Unit tests.
- Model tests.
- View tests.
- Authentication tests.
- Payment tests.
- Cart tests.
- Vendor tests.
- AI tests.
- GeoDjango tests.

Do not invent test coverage claims.

## Part 8.2 — Required test cases

At minimum, verify:

### Authentication
- Customer registration.
- Vendor registration.
- Login.
- Logout.
- Account activation.
- Password reset.
- Role-based access.

### Vendor
- Vendor approval.
- Vendor dashboard access.
- Vendor ownership checks.
- Menu creation.
- Restaurant image upload.
- Licence image privacy.

### Customer
- Restaurant browsing.
- Menu browsing.
- Cart add/update/remove.
- Multiple vendors in cart.
- Checkout.
- Order history.
- Order access restrictions.

### Payments
- Razorpay test flow.
- Payment signature verification.
- Invalid payment rejection.
- PayPal sandbox flow.
- Correct amount and currency checks.
- Duplicate callback handling.

### Location
- GeoDjango imports.
- PostGIS connection.
- Nearby restaurant queries.
- Spatial data operations used by the application.

### AI
- Guest chatbot.
- Customer chatbot.
- Vendor chatbot.
- Missing API key behaviour.
- Provider failure behaviour.
- Rate limiting.

### Media
- Public image upload.
- Image retrieval.
- Private licence access denial.
- Media persistence after redeployment.

### Production
- `DEBUG=False`.
- `manage.py check --deploy`.
- Static asset loading.
- Health endpoint.
- Database connection.

## Part 8.3 — CI checks

Create a test workflow that runs on pull requests and pushes.

At minimum:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Add linting and dependency vulnerability checks where practical.

Use a PostgreSQL test service with PostGIS when the tests require spatial database functionality.

Do not use SQLite as the only CI database if GeoDjango tests require PostGIS.

Do not allow a failing test suite to deploy.

### Phase 8 acceptance criteria

- [ ] Existing tests inventoried.
- [ ] Critical tests added or repaired.
- [ ] PostgreSQL/PostGIS CI environment available.
- [ ] Django checks pass.
- [ ] Tests pass.
- [ ] Security checks reviewed.
- [ ] No deployment on failed tests.

---

# PHASE 9 — GitHub Actions and Render CI/CD

## Part 9.1 — Deployment strategy

Prefer the simplest deployment flow that satisfies the test gate.

Recommended initial strategy:

1. GitHub Actions runs tests.
2. If tests fail, workflow fails and deployment stops.
3. If tests pass, GitHub Actions triggers the Render deploy hook.
4. Render deploys the approved commit from the connected repository.
5. Render runs its build and deployment process.
6. Health checks verify the new deployment.

Disable Render's independent automatic deployment if it would bypass the test gate.

A deploy hook is a secret. Store it in GitHub Actions Secrets.

Do not print the hook URL in logs.

## Part 9.2 — GitHub workflow

Create a workflow such as:

`.github/workflows/deploy-render.yml`

It should include:

- Checkout.
- Python setup.
- Dependency installation.
- PostgreSQL/PostGIS test database setup.
- Environment setup for tests.
- Django checks.
- Migration consistency check.
- Automated test suite.
- Optional lint/security checks.
- Deployment trigger only on successful tests.

Use branch protection or equivalent pull-request checks where available.

## Part 9.3 — Docker image strategy

For the initial deadline, Render can build directly from the repository's Dockerfile after the test gate.

Do not add GHCR merely to make the architecture look more complex.

If a separate immutable image pipeline is later required:
- Build image in GitHub Actions.
- Tag with commit SHA.
- Push to GHCR.
- Configure Render image-backed deployment.
- Trigger deployment with the exact image tag/digest.

Understand that image-backed services do not automatically deploy just because a new image is pushed; a deploy hook or explicit redeployment is required.

Use public GHCR images only if the project is safe to expose. Never bake secrets into an image.

## Part 9.4 — Rollback

Document:
- How to identify the last healthy deployment.
- How to roll back to a previous deployment.
- How to revert a code change.
- How to handle database migration rollback safely.

Do not assume application rollback automatically reverses database migrations.

### Phase 9 acceptance criteria

- [ ] GitHub workflow exists.
- [ ] Tests run successfully.
- [ ] Failed tests block deployment.
- [ ] Render auto-deploy cannot bypass the gate.
- [ ] Deploy hook is secret.
- [ ] Successful workflow triggers deployment.
- [ ] Rollback procedure documented.

---

# PHASE 10 — Render Service Creation

## Part 10.1 — Render account and GitHub connection

Ask the user to connect their GitHub account to Render.

Verify that the repository is accessible.

Do not create duplicate services without checking the dashboard.

## Part 10.2 — Create the service

Create one Render Web Service.

Configuration:

- Repository: `kr-aditya18/foodonline`
- Branch: verified deployment branch.
- Runtime: Docker.
- Plan: Free.
- Region: choose the nearest suitable available Render region, preferably Singapore if available.
- Health-check path: `/health/`.
- Auto-deploy: disabled if GitHub Actions controls deployment.
- Dockerfile path: actual audited Dockerfile path.

Do not add:
- Paid persistent disks.
- Paid Render Postgres.
- Paid workers.
- Paid cron jobs.
- Paid Redis.
- Paid Nginx infrastructure.

## Part 10.3 — Environment configuration

Add all required production variables through the Render dashboard.

Use exact variable names from the final code.

Do not add unused variables simply because they exist in an old sample file.

## Part 10.4 — Initial deployment

Trigger the first deployment only after:
- Docker build passes.
- Environment variables are ready.
- Database is accessible.
- PostGIS is enabled.
- Media storage is configured.
- Migrations have been reviewed.

Inspect build logs and runtime logs.

Fix actual failures rather than repeatedly redeploying without diagnosis.

### Phase 10 acceptance criteria

- [ ] Render service created.
- [ ] Free plan confirmed.
- [ ] Docker deployment successful.
- [ ] Runtime environment variables configured.
- [ ] Health check passes.
- [ ] Application responds through its temporary Render hostname.

---

# PHASE 11 — Custom Domain: foodonline.online

This is a critical requirement.

The canonical public URL must be:

`https://foodonline.online`

Do not use a different final domain.

## Part 11.1 — Add custom domain in Render

In the Render service settings:

1. Open Custom Domains.
2. Add `foodonline.online`.
3. Add `www.foodonline.online`.
4. Follow the exact DNS records Render displays.
5. Verify the domains in Render.

Do not guess DNS record values.

## Part 11.2 — Configure DNS

The user owns the domain.

Ask the user to open the domain registrar's DNS management page.

Use the exact DNS values displayed by Render.

Configure:
- Apex/root domain.
- `www` hostname.
- Any verification records Render requires.

Do not delete unrelated DNS records.

Do not break existing email records such as MX, SPF, DKIM or DMARC.

If a conflicting record exists, explain the conflict before changing it.

## Part 11.3 — Canonical domain behaviour

Desired behaviour:

```text
http://foodonline.online
        |
        v
https://foodonline.online

https://www.foodonline.online
        |
        v
https://foodonline.online
```

Render automatically provisions and renews managed TLS certificates for verified custom domains.

Do not install Certbot.

Do not upload manually generated certificates unless Render explicitly requires something unusual.

## Part 11.4 — Domain verification

Test:

```bash
curl -I http://foodonline.online
curl -I https://foodonline.online
curl -I https://www.foodonline.online
```

Verify:
- DNS resolution.
- TLS certificate validity.
- HTTPS redirect.
- Canonical host redirect.
- No mixed-content errors.
- Correct Django host handling.

## Part 11.5 — Public URL policy

The portfolio, README, email templates and SEO metadata must use:

`https://foodonline.online`

Render's automatically assigned `onrender.com` hostname will continue to exist as a platform hostname. It must not be used as the advertised canonical URL.

### Phase 11 acceptance criteria

- [ ] Apex domain added.
- [ ] www domain added.
- [ ] DNS configured using Render-provided values.
- [ ] Domain verified.
- [ ] TLS certificate active.
- [ ] HTTP redirects to HTTPS.
- [ ] www redirects to apex.
- [ ] Canonical URL is foodonline.online.

---

# PHASE 12 — Uptime Monitoring and Free-Plan Management

## Part 12.1 — UptimeRobot

Create an HTTP(s) monitor for:

`https://foodonline.online/health/`

Configure a five-minute interval if available on the chosen free plan.

Enable email alerts.

Do not monitor expensive endpoints.

## Part 12.2 — Important Render usage calculation

Render provides 750 free instance-hours per workspace per calendar month.

A single continuously running free web service requires approximately:

- 720 hours in a 30-day month.
- 744 hours in a 31-day month.

This leaves very little spare capacity in a 31-day month.

If the service is kept warm by monitoring, it can consume almost the entire allowance.

Monitor the actual usage dashboard.

Do not create additional free services in the same workspace without checking shared instance-hour usage.

## Part 12.3 — Database monitoring

Record:
- Storage use.
- Compute-hour use.
- Egress.
- Connection failures.
- Query errors.

Do not let the database silently reach quota.

## Part 12.4 — Media monitoring

Record:
- Storage consumed.
- Request counts.
- Public and private object access.
- Failed uploads.

## Part 12.5 — Backups

Implement a regular PostgreSQL export procedure.

The backup must be stored outside the database instance.

Use an appropriate storage location with adequate free allowance.

Verify that a backup can actually be restored.

Do not claim backups exist merely because an export command was written.

## Part 12.6 — Monitoring limitations

UptimeRobot reduces the chance of Render inactivity spin-down.

It does not guarantee:
- No platform restarts.
- No database cold starts.
- No account suspension.
- No quota exhaustion.
- No provider outage.
- Guaranteed uptime.

Explain this honestly to the user.

### Phase 12 acceptance criteria

- [ ] UptimeRobot monitor configured.
- [ ] Email alerts verified.
- [ ] Render instance-hour usage checked.
- [ ] Database quota monitored.
- [ ] R2 quota monitored.
- [ ] Backup created.
- [ ] Backup restore tested.

---

# PHASE 13 — Full Application Smoke Test

Do not declare the deployment complete until these tests pass on the custom domain.

## Part 13.1 — Website

- Homepage opens.
- HTTPS works.
- No certificate warnings.
- Static assets load.
- Images load.
- No critical browser console errors.
- Mobile layout works.

## Part 13.2 — Authentication

- Customer registration.
- Customer login.
- Logout.
- Account activation email.
- Password reset.
- Vendor registration.
- Admin login.

## Part 13.3 — Multi-vendor workflow

- Vendor restaurant listing.
- Menu creation.
- Customer restaurant browsing.
- Add items from multiple vendors.
- Quantity updates.
- Cart totals.
- Checkout.
- Order creation.
- Customer order history.
- Vendor order visibility.
- Vendor ownership restrictions.

## Part 13.4 — Payment sandbox

- Razorpay test payment.
- Razorpay callback/signature validation.
- PayPal sandbox payment.
- Failed payment handling.
- Duplicate callback handling.

Never use real payment credentials for the public demo unless separately authorized.

## Part 13.5 — AI assistant

- Guest chatbot.
- Customer chatbot.
- Vendor chatbot.
- API failure fallback.
- Token/rate limiting.

Do not let an AI provider outage break the core website.

## Part 13.6 — GeoDjango

- Database reports PostGIS.
- Spatial queries execute.
- Location-based restaurant functionality works.
- No GDAL/GEOS runtime errors.

## Part 13.7 — Media

- Public image upload.
- Image retrieval.
- Private licence protection.
- Media persists after redeployment.

## Part 13.8 — Final domain

Test:

`https://foodonline.online`

This is the only public URL to advertise.

### Phase 13 acceptance criteria

- [ ] Homepage works.
- [ ] Authentication works.
- [ ] Customer workflow works.
- [ ] Vendor workflow works.
- [ ] Multi-vendor cart works.
- [ ] Payment sandbox works.
- [ ] AI assistant works or fails gracefully.
- [ ] GeoDjango works.
- [ ] Media persists.
- [ ] HTTPS and redirects work.
- [ ] No critical errors.

---

# PHASE 14 — SEO and Portfolio Readiness

Perform this phase after deployment is stable.

## Part 14.1 — Technical SEO

Check:
- Page titles.
- Meta descriptions.
- Canonical URLs.
- Open Graph metadata.
- Robots.txt.
- XML sitemap.
- Mobile responsiveness.
- Broken links.
- HTTPS.
- Image alt text.
- Page loading performance.

## Part 14.2 — Domain consistency

All canonical URLs should use:

`https://foodonline.online`

Do not generate canonical links using the Render hostname.

## Part 14.3 — Search Console

Prepare Google Search Console verification.

Submit the sitemap after the website is publicly accessible.

Do not promise immediate indexing or ranking.

## Part 14.4 — README

Update the GitHub README with:
- Project overview.
- Feature list.
- Technology stack.
- Architecture diagram.
- Deployment workflow.
- Live URL.
- Screenshots.
- Demo credentials only if safe and explicitly intended.
- Known limitations.

Do not expose secrets or private documents.

## Part 14.5 — Portfolio description

Describe the deployment accurately.

Example technical summary:

"Deployed a Dockerized Django multi-vendor food delivery platform using Render, PostgreSQL/PostGIS, Cloudflare R2 and GitHub Actions. Implemented automated testing and deployment gating, managed HTTPS custom-domain configuration, persistent object storage and external availability monitoring."

Do not claim Terraform, Ansible, Kubernetes or AWS were used in this Render deployment if they were not.

### Phase 14 acceptance criteria

- [ ] SEO metadata checked.
- [ ] Sitemap accessible.
- [ ] Robots.txt accessible.
- [ ] Canonical URLs correct.
- [ ] Search Console prepared.
- [ ] README updated.
- [ ] Portfolio description accurate.

---

# 15. Important Engineering Decisions

## 15.1 No Nginx inside Render

Render provides the external reverse proxy and HTTPS termination.

Use Gunicorn directly behind Render's infrastructure.

Only introduce an internal proxy if a real application requirement justifies it.

## 15.2 No persistent local media

Render Free has an ephemeral filesystem.

Never save permanent user uploads to the container filesystem.

Use Cloudflare R2.

## 15.3 No Render Free PostgreSQL for long-term use

Render's Free PostgreSQL database expires after 30 days and has a 1 GB storage limit.

Use Neon Free initially, subject to its quotas.

## 15.4 No SMTP assumption

Render Free blocks outbound SMTP ports 25, 465 and 587.

Use HTTPS-based email delivery.

## 15.5 No automatic deployment bypass

Disable Render's independent automatic deployment if GitHub Actions is responsible for gating releases.

## 15.6 No fake uptime claims

UptimeRobot is a monitoring and wake-up workaround, not a production uptime guarantee.

## 15.7 No unnecessary complexity

Do not add:
- Kubernetes.
- Redis unless required.
- Celery unless required.
- Nginx inside Render.
- Paid monitoring.
- Paid database.
- Paid persistent disk.
- Paid background worker.
- Terraform merely for decoration.

Prioritize a working application over technology collecting.

---

# 16. Execution Rules and Approval Gates

The user wants the website live as soon as possible.

Use two deployment tracks.

## Track A — Minimum viable live deployment

Prioritize:

1. Repository recovery.
2. Production configuration.
3. Neon PostGIS.
4. R2 media.
5. Docker.
6. Render deployment.
7. Custom domain.
8. HTTPS.
9. Smoke tests.
10. UptimeRobot.

## Track B — Post-launch improvements

After the site is live:

1. Full automated test coverage.
2. CI/CD deployment gate.
3. Database backup automation.
4. Monitoring.
5. SEO.
6. README.
7. Portfolio documentation.

Do not delay the first working deployment for optional DevOps enhancements, but do not bypass essential security or data-persistence work.

## Approval gates

Before any action that changes external infrastructure, obtain user approval.

The user must approve:
- Creating Neon resources.
- Creating R2 resources.
- Creating Render services.
- Adding production secrets.
- Running production migrations.
- Changing DNS.
- Changing payment settings.
- Triggering first production deployment.

Never ask the user to share secret values in chat.

---

# 17. First Response Required From Claude

Do not start creating resources immediately.

Your first response must contain:

1. Repository branch and latest commit.
2. Current file structure relevant to deployment.
3. Existing Docker configuration assessment.
4. Existing Render configuration assessment.
5. `.env-sample` variable inventory.
6. Missing or unsafe production settings.
7. GeoDjango/PostGIS dependency assessment.
8. Existing test coverage assessment.
9. Exact deployment blockers.
10. A prioritized implementation plan.
11. Any dashboard actions that require the user.

Clearly separate:

- Verified facts.
- Assumptions.
- Problems found.
- Changes recommended.
- Actions requiring user approval.

After the user approves the audit, begin Phase 1 implementation.

---

# 18. Definition of Done

FoodOnline is considered deployed only when:

- `https://foodonline.online` loads successfully.
- The domain has a valid HTTPS certificate.
- `www` redirects to the apex domain.
- Django runs with `DEBUG=False`.
- PostgreSQL and PostGIS work.
- Media uploads persist through redeployments.
- Core customer and vendor flows work.
- Payment sandbox flows work.
- The AI assistant works or degrades gracefully.
- Health checks pass.
- GitHub Actions blocks failed test deployments.
- UptimeRobot monitoring is active.
- Database backup and restore have been tested.
- Free-tier quotas and limitations are documented.
- The GitHub README points to the correct live URL.

**Final objective: a working FoodOnline website at https://foodonline.online, with no paid hosting resources, no exposed credentials, and a deployment process that can be understood, maintained and demonstrated in interviews.**