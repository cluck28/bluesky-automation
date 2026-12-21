# Dependency security

Approved 2026-12-21.

**Why:** the app only runs on a home network, but its packages can still have security
holes, and nothing was checking for them.

## Approaches

1. **GitHub only (chosen):** Dependabot opens update PRs, and a workflow scans every PR and
   once a week. Nothing to look after on the server.
2. **Scan on the server:** covers what is really running, but doesn't open PRs with fixes or
   check a change before it is merged.
3. **Renovate:** more control than Dependabot, but another app to set up and give access to.

## PR 1: clean up the dependencies

- `requirements.in` lists only what the app uses. `requirements.txt` is generated from it with
  every version pinned. Test and formatting tools move to `requirements-dev.*` and stay out of
  the deployed image, so tests run in their own build stage.
- Upgrade everything to versions without known vulnerabilities. pandas stays on 2.x: 3.0 is a
  major change that no security fix needs.
- Setup uses `.env.example`, which holds placeholders only.

## PR 2: keep them clean

- **Scan:** build the image and scan it with Grype on every PR and weekly. Fail only on high or
  critical problems that have a fix.
- **Dependabot:** weekly, grouped PRs for Python packages, the base image and GitHub Actions.
  Routine Python updates wait 7 days, security fixes don't. Python stays on 3.12.
- **Pinning:** actions by commit, the base image by digest.
- After merging: turn on Dependabot alerts and security updates in the repo settings.

## Not included

Automatic deployment and automatic merging. Someone merges each PR and redeploys.
