# Sample Company Git Workflow

> Fictional sample company content for the OnboardIQ demonstration. This is not an actual company policy.

This guide describes how engineers in the fictional Sample Company repository record work, request review, and integrate changes. It is an example workflow for demonstration only. The repository's checked-in configuration is the source of truth for commands and branch protections when they differ from this narrative.

## Branches

Keep `main` deployable and create a separate branch for each change. Do not commit directly to `main`. Start a branch from an up-to-date `main` unless the work is intentionally based on another reviewed branch.

Use a ticket reference and a short, lowercase description:

| Work | Pattern | Example |
| --- | --- | --- |
| Planned feature | `feature/<ticket-id>-<description>` | `feature/ONB-142-search-filters` |
| Defect correction | `bugfix/<ticket-id>-<description>` | `bugfix/ONB-208-empty-task-list` |
| Urgent production correction | `hotfix/<incident-id>-<description>` | `hotfix/INC-31-token-refresh` |

Use the ticket or incident identifier assigned by the Sample Company tracker. If none exists, ask the work owner to create or identify the tracking item instead of inventing an identifier. Keep a branch focused on one outcome; split unrelated changes into separate branches. A documentation-only change still uses a branch and pull request.

### Starting and updating a branch

1. Confirm the issue or request and the repository you are changing.
2. Fetch the latest remote references, switch to `main`, and update it from `origin/main`.
3. Create the branch using the appropriate prefix and identifier.
4. Check `git status` before editing so unrelated local work is not accidentally included.
5. During development, update your branch with recent `main` changes when needed. For a branch that only you use, rebasing is acceptable if your team is comfortable with it. For a branch shared with others, prefer merging `origin/main` to avoid rewriting their history.

Do not force-push a shared branch. If a remote branch has changed unexpectedly, inspect the commit history and coordinate with its contributors before rewriting or deleting anything.

## Commits

Make small commits that capture one coherent step. A reviewer should be able to understand why a commit exists from its summary and diff. Use a short imperative subject with a type prefix:

```text
feat: add employee search filters
fix: handle an empty task list
docs: explain the local setup
test: cover plan dependency ordering
refactor: simplify task lookup
```

Use `feat`, `fix`, `docs`, `test`, `refactor`, or `build` when it makes the change easier to scan. This example is a convention, not a requirement enforced by every repository. Keep the subject concise; put context, trade-offs, or linked ticket references in the commit body when they help future maintainers.

Before committing, review `git diff` and `git status`. Add only files related to the intended change. Never commit passwords, API keys, access tokens, private certificates, personal data, local `.env` files, generated model files, or database exports. If a secret has already been committed, removing it in a later commit is not enough: notify the appropriate security contact so the credential can be revoked.

## Pull requests

Push the branch and open a pull request against `main`. Draft pull requests are useful for early feedback, but mark the pull request ready only when the change is reviewable. Link the relevant tracker item where one exists.

Include these items in the description:

- **Purpose:** what problem the change solves and who is affected.
- **Changes:** the important behavior or structure introduced.
- **Verification:** commands run and whether they passed, failed, or were skipped.
- **Risk or rollout:** migration, compatibility, data, or operational concerns, if any.
- **Screenshots or examples:** for visible UI or API behavior where they make review clearer.

Do not state that a check passed if it was not run. If a check cannot be run locally, explain why and identify the remaining verification needed. Keep the diff focused; a pull request that mixes unrelated formatting, dependency changes, and behavior changes is harder to review.

## Review and approval

Every pull request needs at least one approval from a teammate other than its author. Authors cannot approve their own changes. Reviewers examine correctness, readability, tests, security-sensitive behavior, and consistency with nearby code. The details of reviewer and author responsibilities are in `code_review.md`.

An approval is not a substitute for passing automated checks. Conversely, passing checks does not replace the required human review. Do not merge while requested changes remain unresolved. If an approved pull request changes substantially afterward, ask the reviewer to look again before merging.

## Merge strategies

Use the merge option enabled by the repository and agreed by the team. For this sample workflow, squash merge is the default for a focused feature branch: it creates one integration commit on `main` while retaining the pull request discussion. If the repository explicitly requires a merge commit or rebase merge, follow that setting. Do not manually rewrite `main` or bypass branch protection.

Before merging, verify that:

1. The pull request targets the intended base branch.
2. At least one teammate has approved it.
3. Review comments are resolved or the reviewer and author have explicitly agreed on the remaining discussion.
4. Required automated checks pass.
5. The final diff contains no unrelated files or credentials.

## Resolving merge conflicts

When `main` and your branch change the same lines, pause before choosing which version to keep. Fetch current references and update your working branch using the team's normal method. Open each conflicted file and understand both changes. Remove conflict markers only after combining or intentionally selecting the correct behavior. Run the relevant tests and inspect the final diff. Push the resolved branch and ask for another review if the resolution changes behavior or invalidates the original review.

If the conflict involves generated files, lock files, migrations, or security-sensitive code, ask the maintainer responsible for that area rather than guessing. Do not discard another contributor's work simply to make the merge complete.

## Hotfixes and branch cleanup

Hotfixes use the `hotfix/` prefix and should address only the tracked incident. Treat urgency as a reason to coordinate quickly, not as permission to skip review, tests, or secret handling. If the normal path is blocked, contact the repository maintainer and incident owner; do not invent an approval bypass.

After a pull request is merged, remove the remote feature, bug-fix, or hotfix branch using the repository's normal controls. Delete the local branch once it is no longer needed. Keep `main` and any release branches. Confirm the pull request is merged before deleting a branch, and do not remove a branch another contributor still uses.

## Common problems

- **The branch name has no ticket ID:** confirm the identifier with the request owner; do not create a made-up tracker number.
- **A push is rejected:** fetch and inspect the remote history. Coordinate before using force push, especially on shared branches.
- **Checks fail only in CI:** compare the command, Python or Node version, and environment to the documented setup. Reproduce the failure locally when possible and include relevant logs without secrets.
- **A reviewer and author disagree:** state the technical concern and evidence in the pull request. Ask the code owner or maintainer for a decision when discussion does not resolve it.
- **A change contains a credential:** stop sharing the branch or artifact and report the exposure. Rotate the credential through the approved process; do not rely on deleting the line alone.
