# ARC database archive handling

The public repository contains a previously tracked historical PostgreSQL
archive under backup/. The existing .gitignore entry cannot remove tracked
objects or historical Git blobs. Archive metadata inspection does not
establish that the archive is safe to distribute. Treat the contents as
unclassified pending an independent confidential review.

## Immediate containment and review

- The repository owner should assess whether temporarily restricting public
  access is appropriate, considering downstream users, forks and deployment
  integrations. A visibility change does not recall existing downloads.
- Review the archive in an approved isolated environment, without restoring
  into production, printing records, uploading raw data to CI artifacts, or
  sharing the archive with another service. Review executable schema objects,
  data scope, credentials and personal/customer information.
- If exposure is confirmed, follow the organization's incident process,
  rotate affected credentials, assess access history and applicable
  notification obligations. Do not put evidence containing records in GitHub.
- Obtain explicit approval before deleting tracked files, rewriting history,
  force-pushing, changing visibility, or coordinating fork/cache cleanup.
  Those operations are not performed by this change.

## Future archive prevention

The archive-guard workflow checks added, copied, modified, renamed or
type-changed paths in pull requests against the backup directory and common
database file extensions. It does not inspect file contents, prove absence
of secrets, block direct pushes, or scan existing history. It can flag
legitimate fixtures; review exceptions narrowly rather than disabling the
guard. The workflow uses sparse checkout to avoid checking out backup
files, but Git fetch can still transfer historical objects.

Require this check in the applicable branch protection or ruleset after
review and successful CI. Configure protections independently; merging
this workflow alone does not enforce them. Maintain a separate private
secret-scanning and data-classification process.

## Migration dependency

The reviewed staging operator workflow and historical PostgreSQL rehearsal
currently depend on the pinned archive. Do not remove it from the checkout
until a reviewed schema-only/synthetic-reference replacement has been
qualified and all relevant build and migration workflows have been
updated. Keep any approved original archive in an appropriately restricted
storage location with documented access and retention. Do not publish a
replacement archive before independent review; schema-only SQL can itself
contain sensitive definitions or executable objects.

No existing archive is removed and no live database changes are performed
by this policy. Its purpose is to reduce new exposure while an authorized
operator decides the containment and migration plan.
