# Deployment operations

This document records the deployment setup and the operational choices made for SchoolAssist. Secrets and credential values belong only in the VPS environment files or GitHub Environment secrets; never add their values here.

## Current deployment state

- Dev is deployed and available at `https://dev.schoolassistgh.com`; its school, platform-admin, and API hosts are `dev.schoolassistgh.com`, `dev-admin.schoolassistgh.com`, and `dev-api.schoolassistgh.com`.
- Production's first deployment has completed. The school and platform-admin frontends respond at `app.schoolassistgh.com` and `admin.schoolassistgh.com`; `api.schoolassistgh.com` is now responding as well.
- Both stacks run on the existing Hetzner VPS under `/home/kris/school-management-system/{dev,prod}`. Host Caddy serves the static frontends and proxies API requests to loopback ports `18100` (dev) and `18200` (production).
- The VPS keeps `.env.dev` and `.env.prod` in the matching stage directory. Production has `EMAIL_ENABLED=false` while the SES account remains in the sandbox.
- `CLOUDINARY_ROOT_FOLDER` remains environment-specific. Profile-picture and school-logo upload paths read it at upload time through stable callables, so migration history does not capture the dev or production folder name.

## CI and deployment flow

- Pull requests into `dev` or `main` run CI checks. Pull requests do not deploy.
- Pull requests into `main` must come from the repository's `dev` branch. Direct pushes to `main` are blocked by the GitHub ruleset.
- A push to `dev` or `main` deploys only after the backend, frontend, and image-build checks pass. The reusable deployment workflow selects the development or production GitHub Environment from the branch.
- Deployments share one GitHub concurrency group because both stages use the same VPS. This prevents dev and production deploys or image cleanup from racing each other.
- The workflow builds and publishes the backend image to GHCR using its full commit SHA. Compose deploys that immutable SHA tag. After a successful deployment, the workflow adds a `dev-<sha>` or `prod-<sha>` tag and runs registry retention.
- Frontend build output is uploaded to a new SHA-named release directory. After the backend passes health checks, Caddy's `current` symlinks switch atomically to the new frontend releases; a separate deploy step reasserts and verifies both links before the workflow can succeed.
- A production deployment starts PostgreSQL, runs the configured R2 database backup, applies migrations, starts the services, waits for health, switches the frontends, then performs cleanup. The backup invocation closes stdin (`</dev/null`): without that, its `docker compose exec` could consume the remaining commands from the SSH `bash -s` script, making the step exit successfully after the backup before migrations and service startup.
- The deploy workflow copies small operator helpers to `~/school-management-system/ops/`. Use `logs.sh <dev|prod> <service>` to follow backend, database, Redis, or Celery logs. Use `recreate.sh <dev|prod> <backend|celery-worker|celery-beat>` to apply updated environment values to one application service; production recreation prompts for confirmation.
- On the first production deployment, both frontend `current` links were missing even though the release files existed. They were manually pointed to the deployed release. The shared workflow now reasserts and verifies both links; successful dev and production deployments have each logged verification for both frontends.
- During the first production API check, only PostgreSQL was running and Caddy returned 502. The deploy log ended after the successful backup even though the workflow run passed. Closing stdin on the backup call fixed the premature SSH script termination; `api.schoolassistgh.com` now responds.

## Production backup and restore status

- A production database restore drill was completed on 2026-11-30 using encrypted object `postgres/restore-check-20261130T070246Z.dump.age`. The 493,520-byte object decrypted to a valid PostgreSQL custom archive (1,005 TOC entries; 220 table-related entries) and restored into a temporary PostgreSQL 16 container isolated with `--network none` and tmpfs storage. The restored database had 110 public tables and measured 15 MB, matching production. The temporary container and age identity copy were removed after verification.
- The three older R2 objects from 2026-11-30 were each only 1,066 bytes and decrypted to archives with no restore entries. Treat them as invalid backups; the successful restore applies to the separately generated `restore-check` object only.
- A systemd timer is installed and enabled for a daily production backup at 02:00 UTC (Africa/Accra). The service was manually run successfully on 2026-11-30 and uploaded `postgres/20261130T071428Z.dump.age` at 493,520 bytes. The timer's first scheduled run is 2026-12-01 at 02:00 UTC.
- Cloudflare R2 lifecycle retention is configured on bucket `schoolassist-prod-backups` for prefix `postgres/`, expiring objects after 30 days. Cloudflare may take up to 24 hours after expiry to remove objects.
- A Healthchecks.io check is configured for the same daily 02:00 UTC schedule, with a one-hour grace period and email notifications enabled. Its ping URL is stored in `.backup.env` as `BACKUP_HEALTHCHECK_URL` (mode 600); never paste or log the URL.
- The backup helper pings Healthchecks only after the encrypted object is uploaded and confirmed with `head-object`; any backup command failure signals `/fail`. The helper update has been deployed and the production service run produced a Healthchecks ping. Alert delivery trouble is logged without hiding the backup's actual result.
- Review the invalid 1,066-byte objects deliberately rather than relying on them for recovery.

## Production upload storage

- Production migration uploads resolve to Cloudflare R2 bucket `schoolassist-prod-files`, under the `migration/` prefix. Runtime inspection confirmed `MIGRATION_FILE_STORAGE=r2`, private cache control (`private, no-store`), no public ACL, and signed URL support; application downloads are served through the authenticated migration API.
- A rejected migration upload keeps its filename and rejection reason, but the original spreadsheet is deleted immediately. An import still in progress keeps its private R2 file until the import is fully saved; then the file is deleted. Migration `0007` removes the obsolete 30-day `retention_until` field and is applied in production. No timer or lifecycle rule is needed for rejected migration uploads.
- Student and teacher bulk-import failure spreadsheets contain row data and failure reasons. Keep them available for 24 hours, then delete them. They remain on private local disk, backed by a dedicated Docker volume shared by the backend and Celery worker so deploys do not discard them early; Celery Beat schedules hourly cleanup, while download requests also reject and remove an expired file.
- The bulk-import failure volume is temporary operational data, not a backup. No R2 lifecycle rule is needed for these exports under this policy.

## Retention and rollback

- Frontend files: keep the active release plus the three most recent previous releases for each frontend in each environment. Older directories are removed only after deployment and both frontend switches succeed.
- VPS backend images: remove unused tags from the SchoolAssist backend image repository after successful deployment. Any image ID used by a container is retained, including the active dev and production images. Cleanup is scoped to this repository and never prunes images for other VPS projects.
- GHCR backend images: retain the four most recent successful deployment versions for `dev` and the four most recent for `prod`. The SHA tag remains the deploy reference; the stage-prefixed tag lets the cleanup script distinguish environment history. GHCR versions published before stage-prefixed tags existed are left untouched because their environment cannot be inferred safely.
- GHCR deletion uses the workflow's `GITHUB_TOKEN`. In the package settings, grant this repository's GitHub Actions workflow **Admin** access under **Manage Actions access**. Registry cleanup is non-blocking: a permission failure is shown in the workflow log but does not invalidate a deployment that already succeeded.
- Rollback images are retained in GHCR and can be pulled again; the VPS is not used as the historical image archive. Database schema changes still require a forward-fix or restore plan rather than an automatic old-image rollback.

## Email and current blockers

- The `schoolassistgh.com` SES domain identity is verified in `eu-north-1`, and DKIM is successful. Dev tests succeeded for both the internal sender (`noreply@team.schoolassistgh.com`) and guardian sender (`noreply@notify.schoolassistgh.com`) using a verified recipient.
- SES production access is awaiting a response on the AWS Support case. Until approval, sandbox recipient verification applies; production email stays disabled.
- Before broad production launch, complete the production backup restore drill, end-to-end school acceptance flow, and the remaining security/operations checks in the [deployment readiness checklist](deployment-readiness-checklist.md).

## Related files

- Deployment workflow: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) and [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml)
- Deployment Compose: [`compose.deploy.yml`](../compose.deploy.yml), [`compose.dev.yml`](../compose.dev.yml), and [`compose.prod.yml`](../compose.prod.yml)
- Frontend and Caddy routing: [`deployment-caddy.md`](deployment-caddy.md)
- GHCR retention helper: [`deploy/cleanup-ghcr-versions.py`](../deploy/cleanup-ghcr-versions.py)
- Production database backup: [`deploy/backup-prod-postgres-r2.sh`](../deploy/backup-prod-postgres-r2.sh)
- VPS operator helpers: [`deploy/ops/logs.sh`](../deploy/ops/logs.sh) and [`deploy/ops/recreate.sh`](../deploy/ops/recreate.sh)
