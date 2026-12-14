<!-- markdownlint-disable MD024 -->
# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Changed

- When the Quilt stack passes `QUILT_STACK_DATABASE`, **View Related**, and the linked-package search when no package bucket is configured, read its stack-wide package tables in one Athena query; with a package bucket, linked packages still come from the bucket's packages view. Without `QUILT_STACK_DATABASE`, as in a standalone deployment, the per-bucket tables are searched as before (#437, #NNN)
- Package searches match the configured metadata key in any case: `Experiment_ID` in a package's metadata matches `experiment_id`, a key configured with capitals now finds packages, and pushing a package that writes the key in another case redraws the entries it names (#NNN)

## [0.22.4] - 2026-11-06

### Changed

- App Canvas buttons act on the entry Benchling records for the canvas they were clicked on, read with one canvas lookup per click. A button rendered for a different entry is refused, as is a click whose canvas can't be read, so nothing is queued or redrawn for it
- A button for one of the Canvas actions must name the entry it was rendered for, read the way that action's handler reads it; a button that names none is refused. Clicks on buttons that no action handles act on the canvas's own entry
- Before redrawing a Canvas after a package event or a packaging run, the webhook checks that Benchling records the canvas as the entry's own, and skips the redraw when it doesn't. Package events skipped this way are logged as `skipped_canvas_mismatch` and not retried. When the canvas lookup itself fails (a timeout, connection error, rate limit or server error), the package event is retried instead; a linked entry's canvas is skipped for that event

## [0.22.3] - 2026-11-06

### Changed

- The App Canvas reads a package's `entry.json` only from the package's own folder (`<bucket>/<package>/entry.json`, any version), where the webhook writes it. If the manifest points `entry.json` anywhere else, including a local file, it isn't read and the Canvas shows the package's metadata instead. The accepted-review seal (`linked_packages.json`) is read the same way; a seal outside the folder fails the Canvas update, as an unreadable seal already did
- When the packaging pre-check rejects a package because of a schema kept outside the bucket of the workflows config, the reason shown on the Canvas, in the packaging status and by **Link** names only the workflow; the detail goes to the webhook's log. Schemas in the config's bucket still show the full validation message. In strict mode (**Link**), a schema outside the config's bucket that can't be loaded, parsed or checked gives the same fixed reason
- The setup wizard, `create-secret`, `sync-secrets`, `validate` and `deploy` print a prominent warning when a profile or secret has no package bucket (bucketless mode) or has webhook signature verification turned off, explaining what each allows

## [0.22.0] - 2026-10-28

### Added

- **View Related** on an entry's App Canvas lists the packages under the entry package's prefix that are not linked to the entry, other than other entries' own packages, newest first and five to a page, with Previous and Next; packages in other buckets are listed read-only (#424)
- **Link** on a related package links it to the entry with a revision that changes only its metadata, setting `experiment_id` to the entry's display ID, or adding the display ID to `eln_entry` when the package already lists entries there or names another entry. The package's workflow is checked first, a package sealed by an accepted review is refused, and the Canvas says why a link failed (#424)

## [0.21.6] - 2026-10-28

### Security

- certifi is upgraded to 2026.10.23, so the webhook's Python HTTPS clients no longer trust the eMudhra roots emSign ECC Root CA - G3, emSign ECC Root CA - C3 and emSign Root CA - C1 (#422)

## [0.21.5] - 2026-10-26

### Added

- `auto_packaging` in the webhook secret (`packages.autoPackaging` in a profile config, synced by `sync-secrets`). The setup wizard asks "Package entries automatically on every entry event?" with the package settings; answering No turns it off. When `"false"`, `entry.created` and `entry.updated.fields` events and new Canvases no longer queue a packaging run: the Canvas is drawn from the entry's current package, or shows "Package Not Created", with the time it was drawn in the footer, and an entry is packaged only when a user clicks **Update Package** or accepts its review. Review events still run so that acceptance seals the package and reopening unseals it. Defaults to `"true"`, so existing deployments are unchanged. The secret is re-read within about a minute, so no redeploy is needed. An unparseable value is a configuration error (#395, #392)
- The setup wizard keeps an existing secret's `auto_packaging` value when it rebuilds a profile from the secret, so re-running the wizard does not turn automatic packaging back on

### Fixed

- The App Canvas says "Package Not Created" for an entry whose package does not exist yet, instead of showing catalog and sync links to a package that isn't there

## [0.21.4] - 2026-10-13

### Changed

- `fields` in the package metadata (`entry.json`) now holds each field's `displayValue` instead of its `value`, so a dropdown or entity-link field shows the option's or entity's name (`"Assay"`), not its Benchling ID (`sfso_…`). `customFields`, which have no `displayValue`, still hold their `value`. The raw `value` stays in `entry_data.json` (#418)

## [0.21.3] - 2026-10-13

### Changed

- `fields` and `customFields` in the package metadata (`entry.json`) now map each snake_case key straight to the field's `value` (`"experiment_type": "Assay"`) instead of the whole Benchling field object. The display name, `displayValue`, `type`, and the rest are still in `entry_data.json`. A workflow schema that validated `fields.<key>.value` must now validate `fields.<key>` (#417)

## [0.21.2] - 2026-10-13

### Added

- `pkg_prefix` can contain `{dotted.path}` placeholders filled from the Benchling entry (the data saved as `entry_data.json`). `pkg_prefix = "{creator.handle}"` names each notebook package under its creator's handle (`jdoe/EXP00000001`), so it sits beside that user's raw-data packages. Any character in a filled-in value that a Quilt package name can't contain becomes `-` (`ernest.prabhakar` → `ernest-prabhakar/EXP00000001`). The S3 export folder follows the same name. A prefix without placeholders (default `benchling`) works exactly as before, and there is no new setting (#407)
- Package-revision events are filtered by `pkg_prefix` as a pattern, where each placeholder matches one path segment. A literal prefix filters exactly as before (#407)
- If a placeholder has no value in the entry (for example, the creator has no handle), the entry is not packaged. Its App Canvas says "This entry can't be packaged" and names the missing value, still listing linked packages but with no Browse button. The webhook logs an error naming the placeholder and the entry, and drops the packaging request instead of retrying it. It never falls back to another prefix (#407)
- The package metadata (`entry.json`) now includes the entry's schema `fields` and `customFields`, keyed by snake_case versions of their display names ("Experiment Type" → `experiment_type`), with the original display name kept as `name`. A bucket workflow can now require or validate values the scientist enters in Benchling. Both keys are always present (`{}` when empty); `entry_data.json` still holds the raw entry. If two names give the same key, later ones get `_2`, `_3`, …; a name with no letters or digits is skipped; both are logged as warnings (#409)
- README section on the package metadata, with a sample `entry.json` and a workflow schema that validates a field (#409)

### Fixed

- The App Canvas now says why the bucket's Quilt workflow rejected an entry package, or that packaging stalled, instead of "Package Not Created" forever (#408)
- Only a review status that unlocks the entry in Benchling (`IN_PROGRESS`, `REJECTED`, `RETRACTED`) unseals its package. A missing status, `NEEDS_REVIEW`, or any status Benchling adds later now keeps the seal instead of removing it (#404 follow-up)
- A late or redelivered acceptance event older than the staged seal is dropped instead of repinning the linked packages over a newer acceptance (#404 follow-up)
- If the linked-package search fails during an acceptance, the webhook now fails closed: it keeps any existing seal (or stages a pending one so ordinary events keep refusing to push), pushes nothing, and lets the queue retry the acceptance. Previously it pushed the revision unsealed (#404 follow-up)
- An entry that is accepted in Benchling but has no seal (its acceptance never staged one, or it was accepted before sealing existed) is sealed by its next event instead of being pushed unsealed (#404 follow-up)
- A webhook message without an `id` gets one generated `event_id`, not a new one on every read; the 🔒 Locked heading reads an offset-less acceptance time as UTC and no longer fails on a non-string value (#404 follow-up)

### Security

- At `log_level: DEBUG`, botocore logged the Secrets Manager response, including the Benchling `client_secret`, to CloudWatch. The response is now parsed and logged with only the secret's first and last 4 characters (`6NUP…1234`), the way Benchling displays it; a response that mentions `client_secret` but can't be parsed is omitted from the log (#412)

### Upgrade notes

- Existing `{pkg_prefix}/` packages are not moved. After `pkg_prefix` changes, an entry's Canvas looks for its package under the new name, and that package is created the next time the entry is packaged. If the bucket's Quilt workflow sets a `handle_pattern`, it must accept the new namespaces (#407)

## [0.21.0] - 2026-10-06

### Added

- An accepted Benchling review now seals the entry package, freezing its linked packages at their current revisions in `linked_packages.json`; the webhook stops updating a sealed package until the review is re-opened, and its App Canvas, titled "🔒 Locked", links to the sealed revisions instead of `latest` (#404)

## [0.20.0] - 2026-09-29

### Added

- Linked packages now include packages built from an RO-Crate that conforms to the [Quilt RO-Crate profile](https://w3id.org/quilt/ro-crate) and names the entry. Alongside the configured `pkg_key` (default `experiment_id`), the lookup matches packages whose `eln_entry` list contains the entry's display ID, on the `_packages-view`, bucketless fanout, and Iceberg search paths. An `eln_entry` typed by hand in the catalog as a single string (`"eln_entry": "EXP00001234"`) also matches. No configuration is needed; `experiment_id` links are unchanged, and a package linked more than one way is listed once (#401)
- Linked packages built from an RO-Crate show the crate's creator, producer, instrument, and instrument ID on the App Canvas. Packages linked only by a hand-typed `eln_entry` string or by `pkg_key` show their link alone (#401)
- README section on linking data to an entry by writing an RO-Crate (#401)

### Changed

- The `_packages-view` lookup still lists at most 100 packages per bucket, but now picks them deterministically: packages linked by `pkg_key` first, then those linked only by `eln_entry`, each in name order, so crate packages never displace a tagged one (#401)

### Fixed

- Bucketless Iceberg lookup no longer double-encodes `user_meta`. The query projected `json_format(CAST(m.metadata AS JSON))`, which wraps the JSON document as a JSON string, so every row logged "Athena metadata JSON was not an object" and its metadata degraded to the matched key/value pair. The projection now selects the column raw, and `_parse_user_meta` decodes a double-encoded string defensively (#399)
- The `_packages-view` lookup now escapes quotes in the entry display ID, as the Iceberg lookup already did
- `scripts/check-iceberg-search.sh` now joins the `latest` tag on `top_hash`, as the service does, so it no longer reports matches from older revisions, and it uses the same `eln_entry` match as the service

## [0.19.0] - 2026-07-03

### Added

- Bucketless deployments are now supported: the package bucket configuration is optional, setup and secret creation can omit it, and runtime entry/canvas events skip default package creation when no bucket is configured.
- Linked package discovery now searches all available Quilt package-view buckets in bucketless mode and preserves the source bucket when browsing linked package files or metadata from Benchling canvases.

### Changed

- Bucket-specific S3 IAM permissions are only added when a package bucket is configured, avoiding invalid empty-bucket resource ARNs for bucketless stacks.

## [0.18.0] - 2026-06-15

### Added

- Entries are now searchable by the **human-readable name** of the Benchling objects they reference. `entry.json` gains a `links` array — one `{type, id, name, slug}` entry per referenced object — promoted into the package metadata so `links.name` queries match real names (e.g. find every experiment that references `QB-2743.1`). `name` is resolved from the Benchling API (best-effort `get_by_id`; `null` when the app lacks registry access or the type is unsupported); `slug` is a lossy token parsed from the `webURL` for display/debugging only and is never used as a name

### Changed

- `references.json` renamed to **`links.json`** and reduced to raw discovery facts only — `id`/`type`/`web_url` per link, plus `entities` and `results_tables`. Derived classifications (`category`/`fetchable`/`eventable`/`disposition`) are no longer persisted; they are recomputed from `type` in code at runtime, so the raw archive stays reprocessable and a future classification change needs no re-fetch. `schema_version` bumped to `2`

## [0.17.2] - 2026-04-15

### Fixed

- Canvas during entry export now shows the full navigation layout (Browse/Update buttons, package header, and footer reading "Updating...") instead of a bare "Processing..." placeholder. Update Package is disabled while the export runs; Browse Package stays enabled so the previous package version remains reachable on re-exports
- Packaging requests are now sequenced per entry through a FIFO SQS queue, so `entry.created` and `canvas.created` events for the same entry can no longer race and drop `canvas_id` from `entry.json`

### Removed

- `.canvas_id` S3 sidecar is no longer read or written — per-entry FIFO ordering makes it unnecessary. Existing sidecar objects in S3 from prior deployments are harmless orphans

## [0.17.1] - 2026-04-15

### Fixed

- SQS consumer now waits for Benchling secrets to be populated instead of crashing on fresh deploys. Previously, an empty `BenchlingSecret` (populated later by the external config script) caused `SecretsManagerError` at startup, repeated task failures, and tripped the ECS deployment circuit breaker. The consumer now installs signal handlers first, then loops with bounded exponential backoff (30s → 300s) until secrets load, short-circuiting cleanly on SIGTERM
- `MaxNumberOfMessages` is now capped at `min(10, concurrency)` so tail messages no longer sit in the semaphore backlog eating visibility timeout

## [0.17.0] - 2026-04-14

### Changed

- **Package events via SQS** — EventBridge now routes `package-revision` events through an SQS queue to a dedicated ECS sidecar consumer, replacing the API Gateway `/package-event` route
- Secrets fetching uses a TTL cache with background refresh (prevents 504 on cache miss)
- Dev deploy is hardcoded to standalone
- Integrated-stack deploy now prompts instead of blocking outright
- Dependency updates (#380, #381)

### Added

- SQS dead-letter queue (14-day retention) for failed package events
- Deployment plan displays workflow, Benchling tenant and masked client ID from the secret

### Removed

- `--stage` CLI option — all deployments use a single `prod` stage; the profile determines the environment
- `/package-event` API Gateway route and its EventBridge → API Gateway IAM plumbing

### Fixed

- SQS consumer applies secrets at startup so bucket filter works on first message
- SQS consumer logs use a separate stream prefix; health-check noise filtered server-side

## [0.16.0] - 2026-04-11

### Changed

- EventBridge rule now matches only on `source` and `detail-type` — bucket and prefix filtering moved to the Docker runtime, where values are available from Secrets Manager. This unblocks integrated-mode stacks where the IaC layer cannot reference secret-derived values (#379)
- Canvas footer now shows "Pending update" (honest) instead of "Up to date" (a lie) when no confirmed update timestamp exists (#379)
- Dependency updates — minor and patch bumps across the stack (#378)

### Removed

- `PackagePrefix` CloudFormation parameter (filtering now happens at runtime in the Docker handler) (#379)
- Pending canvas state — the intermediate "Updating..." canvas with disabled buttons and stripped links was removed entirely; the canvas now stays unchanged until the EventBridge package event confirms the update, then renders the final state with a real timestamp (#379)

## [0.15.0] - 2026-04-10

### Changed

- Setup now treats disabled integrated webhooks as an IaC-managed concern: it instructs users to enable the Quilt stack setting through CloudFormation/Terraform instead of mutating the stack directly, avoiding stack drift for customers who manage Quilt via IaC

### Added

- `setup --force` and install-time `--force` support for emergency overrides when direct stack mutation is absolutely necessary
- Focused setup wizard coverage for the new IaC-first integrated enablement flow

### Fixed

- Manual catalog entry in setup now accepts full Quilt catalog URLs and normalizes them to bare DNS names before validation and storage
- Deploy now passes `PackagePrefix` to CDK so the EventBridge rule matches the actual runtime package prefix (previously hardcoded to `"benchling"`)
- Pending canvas now shows full package content with disabled links instead of a bare "Preparing package..." placeholder

## [0.14.0] - 2026-04-08

### Added

- **Async canvas refresh** - Quilt `package-revision` events refresh Benchling canvases automatically via EventBridge, with a two-state "pending → complete" UX
- **Review record events** - `v2.entry.updated.reviewRecord` now triggers the standard entry export workflow

### Fixed

- Canvas-initiated package exports now preserve `canvas_id` in `entry.json`
- Canvas updates use SDK `update_canvas` for reliable async rendering

## [0.13.0] - 2026-02-25

### Added

- Setup now supports an optional Quilt package creation workflow and persists it through config, secret sync, and runtime package requests

### Fixed

- Benchling tenant input is normalized during setup and validation, so bare slugs, hostnames, and full URLs all resolve to the stored tenant slug
- Setup now warns when `--profile` would create a new benchling-webhook config profile without an explicit `--aws-profile`, reducing AWS credential profile confusion
- `logs` auto-refresh now prepares the next frame before clearing the screen, avoiding visible blank redraws
- README setup guidance now recommends `--aws-profile`/`AWS_PROFILE` for AWS credentials and clarifies that Benchling project access must be granted to the app service account

## [0.12.1] - 2026-03-02

### Added

- **Deployment tags** - AWS resources are now tagged with `deployed-by`, `deployed-at`, `profile`, and `git-sha` for traceability in the AWS console

### Fixed

- `logs` command now finds **all** log streams starting with `benchling` across all containers in ECS task definitions (previously only inspected the first container)
- Each distinct `benchling-*` stream prefix is shown as a separate labeled section
- Log group headers condensed to a single line: `Name (ECS) -> stream-prefix (N entries)`
- Health check targets for deployed dev/prod environments now retry until the service is ready (`--wait=120`), instead of failing immediately on a non-200 or unreachable response
- Docker image validation (`docker manifest inspect`) now fails fast with a clear error if ECR is temporarily unreachable, preventing indefinite hangs

### Changed

- Updated pyright to v1.1.408

## [0.12.0] - 2026-02-23

### Added

- Handle `v2.entry.updated.reviewRecord` events by triggering the standard entry export workflow (previously ignored)

## [0.11.2] - 2026-01-27

### Added

- Logs now show which service generated each message with `[service-name]` labels
- Logs display relative timestamps (e.g., "4 minutes ago") for easier reading

### Fixed

- Containers automatically restart after secret updates to pick up new values
- Only services using the updated secret restart (not all services in the stack)
- Improved tenant name validation in secrets manager

## [0.11.1] - 2025-12-27

### Added

- **Custom Athena workgroup for standalone deployments** - Creates webhook-managed workgroup instead of using AWS default, matching the integrated stack behavior and ensuring consistent query results handling

### Fixed

- **Setup wizard UX improvements**
  - Removed duplicate standalone deployment prompt
  - Removed duplicate disable confirmation and clarified impact
  - Clear deployment tracking when configuring integrated mode
- **Status command** - Now waits for ECS rollout completion before exiting
- **Athena workgroup configuration** - Enabled AWS-managed query results in fallback workgroup (fixes "No output location provided" errors)

### Changed

- **Integrated flow** - Improved user experience with clearer prompts and better state management
- **Workgroup resolution** - Automatically uses Quilt-managed workgroup when integrated, creates custom webhook-managed workgroup for standalone deployments (replaces AWS default workgroup)

## [0.11.0] - 2025-12-26

### BREAKING CHANGES

- **Removed ATHENA_RESULTS_BUCKET dependency for AWS-managed workgroups**
  - Removed `ATHENA_RESULTS_BUCKET` environment variable and related infrastructure
  - AWS-managed Athena workgroups handle query results automatically
  - No longer need explicit S3 bucket permissions for Athena query results
  - Removed `ResultConfiguration` from Athena API calls
  - Removed `quilt.athenaResultsBucket` runtime usage (field preserved for config discovery)

### Changed

- **Updated Athena workgroup discovery** - Changed CloudFormation resource logical ID from `UserAthenaNonManagedRoleWorkgroup` to `BenchlingAthenaWorkgroup` to align with new Quilt stack naming convention
- **Simplified PackageQuery** - Removed unused `boto3` import and `athena_output_bucket` parameter

### Fixed

- **Test compatibility** - Fixed `test_package_query.py` tests after removing `boto3` module dependency

### Why This Works

AWS-managed workgroups handle query results automatically:

1. Query results location is managed by the workgroup configuration
2. `athena:GetQueryResults` API returns data directly (no S3 access needed)
3. Workgroup configuration takes precedence over client-side `ResultConfiguration`

When workgroups have AWS-managed query results enabled, you cannot specify `ResultConfiguration` in API calls - AWS handles the result location automatically.

## [0.10.0] - 2025-12-24

### BREAKING CHANGES

- **Removed unused Iceberg configuration fields** (#317)
  - Removed `quilt.athenaUserPolicy`, `quilt.athenaResultsBucketPolicy`, and `quilt.athenaResultsBucket`
  - Existing configurations with these fields will continue to work (backwards compatible)

- **Simplified IAM permissions model** (#317)
  - Replaced role assumption with direct managed policy attachment
  - Removed `quilt.writeRoleArn`, replaced with `quilt.bucketWritePolicyArn` and `quilt.athenaUserPolicyArn`
  - ECS task role now has policies attached directly (no more `sts:AssumeRole` calls)
  - Setup wizard discovers managed policies instead of roles

### Changed

- **Streamlined CDK stack configuration** - Created minimal `StackConfig` interface separate from `ProfileConfig`
- **Simplified setup wizard** - Removed Iceberg-related prompts
- **Configuration transformation** - New `config-transform.ts` utility for ProfileConfig → StackConfig conversion

## [0.9.9] - 2025-12-23

### BREAKING CHANGES

- **IP filtering now applies to ALL endpoints including health checks** (#312)
  - External monitoring must be added to `webhookAllowList` or IP filtering disabled
  - See [spec/297-ip-whitelisting/MIGRATION-v1.1.md](spec/297-ip-whitelisting/MIGRATION-v1.1.md)

## [0.9.8] - 2025-12-22

### Fixed

- File catalog URLs now include `/latest/` version component (#313)

## [0.9.7] - 2025-12-18

### Fixed

- Config validation in `npm run deploy:dev` - deploy.ts now passes complete config to CDK (#A07)

## [0.9.6] - 2025-12-18

### Added

- Status monitoring after integrated deployment - prompts to watch stack updates in real-time
- `npm run version:verify` - fail-fast git checks before running tests

### Fixed

- CloudFormation parameter defaults - library usage works without explicit `--parameters`
- Gunicorn PORT environment variable - container respects PORT overrides in ECS
- Gunicorn read-only filesystem compatibility - configured `--worker-tmp-dir /dev/shm`

## [0.9.5] - 2025-12-17

### Fixed

- Container starts successfully without AWS credentials (#302)
  - Degraded mode with health checks passing
  - `npm run test:minimal` reproduces CI environment locally

## [0.9.4] - 2025-12-16

Re-released due to failed tag

## [0.9.3] - 2025-12-16

### Added

- On-demand secret fetching from AWS Secrets Manager on every webhook request
- Enhanced logs command with auto-filtering, JSON parsing, color-coded status
- API Gateway log discovery for REST v1 and HTTP v2
- Webhook URL caching from CloudFormation

### Fixed

- Removed Benchling credentials from `/config` endpoint
- Log ordering shows most recent entries

## [0.9.2] - 2025-12-04

### Added

- Degraded startup mode - app starts without Benchling secrets (#288)
- BenchlingSecret auto-discovery from CloudFormation
- Integrated stack indicators in deployment

### Fixed

- CloudFormation parameter name corrected to `BenchlingWebhook`

## [0.9.1] - 2025-12-04

### Added

- Production ASGI server - migrated to Gunicorn with Uvicorn workers
  - 4 workers for parallel request handling
  - JWKS cache pre-warming on startup

## [0.9.0] - 2025-12-03

### Breaking Changes

- **JWKS caching eliminates cold start timeouts** (#227)
  - 80-100x faster webhook processing (cache hit <100ms vs 40-80s)
  - Migration required: destroy and redeploy stack

### Added

- VPC change detection with critical warnings
- Intra-subnet filtering (excludes subnets without NAT)
- Webhook allowlist 'none' keyword

## [0.8.10] - 2025-12-02

### Added

- REST API v1 Resource Policy IP filtering
  - Health endpoints exempt from filtering
  - Free alternative to AWS WAF
- API Gateway CloudWatch logging with IAM role
- [docs/IP-FILTERING.md](docs/IP-FILTERING.md) - comprehensive operational guide

### Fixed

- Security config passed from profile to CDK stack
- IP filtering display logic shows accurate status

## [0.8.9] - 2025-12-01

### Changed

- REST API v1 + Resource Policy architecture
- Network Load Balancer ($16.20/month vs $23 ALB)
- Flexible route handling - supports both direct and stage-prefixed paths

### Added

- Resource Policy IP filtering (free when configured)
- VPC subnet selection with `vpcSubnetIds` config

## [0.8.8]

### Added

- Browse buttons for linked packages in Benchling Canvas
- Read-only package manifest browsing from S3

### Changed

- **BREAKING**: Removed `--config` alias, use only `--profile`
- `PackageFileFetcher` reads manifests directly from S3

### Fixed

- `--profile` flag works for all commands
- Docker filesystem writes eliminated (#258)

## [0.8.3] - 2025-11-18

### Fixed

- Production OIDC role uses correct AWS account (730278974607)

## [0.8.2] - 2025-11-18

### Added

- Production Docker build workflow with SHA-tagged images
- Enhanced logs command with auto-refresh and sectioned display
- ECS service discovery for integrated stacks

### Changed

- Logs auto-refresh every 10s (disable with `--timer 0`)
- Default limit 5 entries per group (was 100)

### Breaking Changes

- `--follow` removed (use `--timer`)
- `--tail` renamed to `--limit`

## [0.8.0] - 2025-11-17

### Breaking Changes

- QuiltStackARN removed from runtime - services resolved at deployment
- Single IAM role - `QUILT_WRITE_ROLE_ARN` only (50% fewer STS calls)

### Added

- `xdg-launch` command - unified config bridge for native/Docker
- `test:local` npm script
- `status --no-exit` flag
- In-memory ZIP processing (33% faster, no TMPDIR)

### Performance

- 16% faster total processing
- 33% faster ZIP extraction
- 50% fewer STS calls

## [0.7.10] - 2025-11-15

### Added

- Enhanced `status` command with health checks
- Auto-refresh with `--timer` flag (default: 10s)

### Fixed

- Catalog matching enforces exact QuiltWebHost match
- CDK destroy no longer requires valid config

## [0.7.9] - 2025-11-15

### Added

- Setup wizard auto-enables Benchling integration in Quilt stack
- `status` and `logs` commands

## [0.7.8] - 2025-11-14

### Added

- Integrated stack mode - reuses BenchlingSecret from Quilt stacks
- Catalog verification prompt
- Version display in Benchling canvas footer

### Changed

- Dockerfile rebuilt with Amazon Linux 2023 and UV package manager
- Setup wizard modularized into phases

## [0.7.7] - 2025-11-13

### Changed

- Improved `--yes` flag validation with detailed error messages
- Auto-detect S3 bucket region

## [0.7.6] - 2025-11-13

### Fixed

- NPX deployment reliability - CDK app not found error
- Default deployment stage corrected to `prod`
- S3 bucket region detection

### Changed

- Removed automatic test execution after deployment

## [0.7.5] - 2025-11-12

### Fixed

- Setup wizard auto-syncs secrets to AWS Secrets Manager
- Region detection uses inferred stack region
- Secret sync uses correct deployment region

## [0.7.4] - 2025-11-12

### Fixed

- Setup wizard auto-syncs secrets
- Profile-aware instructions

## [0.7.3] - 2025-11-06

### Added

- Manifest generation in setup wizard

### Changed

- Centralized ECR image management (quiltdata account)
- Enhanced deployment plan display

## [0.7.2] - 2025-11-06

### Changed

- Running without arguments launches setup wizard
- Profile-aware next steps

### Fixed

- Quilt stack detection without 'quilt' in name
- CLI argument parsing for help/version

## [0.7.1] - 2025-11-04

### Fixed

- `sync-secrets` regression - preserves resolved credentials
- Python secrets resolver accepts both naming conventions

## [0.7.0] - 2025-11-04

### BREAKING CHANGES

Configuration architecture redesigned. See [MIGRATION.md](./MIGRATION.md).

- Config moved: `default.json` → `default/config.json`
- Deployment tracking: shared `deploy.json` → per-profile `{profile}/deployments.json`
- Profile/stage now independent

### Added

- Profile inheritance with `_inherits`
- Deployment history per profile
- Profile management commands

## [0.6.3] - 2025-11-04

### Added

- `npm run test:prod` for production testing (#176)
- `npm run test:dev` for development testing
- Deployment tracking in `~/.config/benchling-webhook/deploy.json`

## [0.6.2] - 2025-11-03

### Changed

- Setup wizard optionally deploys automatically
- Simplified README focused on golden path

## [0.6.1] - 2025-11-03

### Added

- NPX setup wizard (#182)
- Canvas footer with version info

## [0.6.0] - 2025-11-03

### Added

- XDG Configuration Management (#156)
  - Config in `~/.config/benchling-webhook/`
  - Interactive setup wizard
  - Automatic Quilt catalog inference
- Unified test workflow (`test`, `test:local`, `test:remote`)

### Changed

- Configuration model - XDG single source of truth
- npm script reorganization (#175)

## [0.5.4] - 2025-10-30

### Added

- Package naming uses DisplayID (e.g., `PRT001`)
- Upload URL improvements with `?action=revisePackage`
- Development deployment workflow

### Fixed

- WebhookAllowList parameter handling
- QUEUE_ARN migration completed

## [0.5.3] - 2025-10-30

### Changed

- **BREAKING**: Replaced QUEUE_URL with QUEUE_ARN

## [0.5.2] - 2025-10-29

### Added

- Runtime configuration via CloudFormation parameters
- Python tests in npm workflow

### Changed

- Streamlined configuration and CLI output

### Fixed

- Critical deployment failures - missing env vars and secrets

## [0.5.1] - 2025-10-29

### Added

- `manifest` command for Benchling app manifests
- Auto-detect catalog from quilt3 config

## [0.5.0] - 2025-10-29

### Added

- CLI support for npx execution
- Interactive setup with `npx @quiltdata/benchling-webhook init`

## [0.4.14] - 2025-10-29

### Added

- OIDC authentication for npm publishing (#137)

### Changed

- NPM publish workflow - publishes compiled JS

## Earlier versions

See git history for versions 0.1.0-0.4.13
