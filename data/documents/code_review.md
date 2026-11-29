# Sample Company Code Review Guidelines

> Fictional sample company content for the OnboardIQ demonstration. This is not an actual company policy.

These guidelines describe the Sample Company's fictional engineering review practice. Code review is a collaborative check on a proposed change, not a substitute for the author's responsibility to test it. The companion `git_workflow.md` explains branch and merge mechanics; this guide focuses on how authors and reviewers evaluate the change.

## Purpose and scope

Reviewers help identify defects, unclear behavior, unsafe handling of data, missing tests, and maintainability problems before a change is integrated. They should focus on the behavior and risk of the diff rather than personal style preferences. Existing conventions and automated formatters should resolve routine style questions.

Review scope includes application code, tests, configuration, documentation, dependency declarations, and generated files when they are part of the proposed change. A small change still needs the same care appropriate to its risk. A high-impact security or data-handling change should receive attention from a teammate familiar with that area; urgency does not remove the normal approval requirement.

## Author responsibilities

Before requesting review, the author should:

1. Confirm the pull request is focused and targets the intended base branch.
2. Read the full diff, including staged and generated files.
3. Run relevant tests and checks, and report exactly what ran.
4. Explain the purpose, behavior, assumptions, and any known limitation in the pull request description.
5. Point reviewers to risky or non-obvious parts of the change.
6. Remove credentials, personal data, unrelated local edits, and temporary debugging output.

Do not ask reviewers to infer whether tests were run. If a check could not run, explain the reason and the impact. Keep a draft pull request marked as draft until it is ready for a decision. Authors should remain available to answer questions, but review should not require the author to be online at the same moment as the reviewer.

## Reviewer responsibilities and checklist

Reviewers should first understand the problem statement and compare the implementation to that intent. For each meaningful change, consider:

- Does the behavior match the stated requirement, including error paths and boundary conditions?
- Are inputs validated at the appropriate boundary, and are outputs clear to callers?
- Are persistence and transaction boundaries safe? Could partial data remain after failure?
- Are tests isolated from real user, production, or development records?
- Are secrets, sensitive data, or internal identifiers being logged or returned unnecessarily?
- Do tests cover the new behavior and important regressions?
- Are names and control flow understandable to someone new to this code?
- Does documentation explain changes that a user or maintainer needs to know?
- Are dependency or configuration changes justified and scoped?

Comments should be specific and actionable. Explain the concern and, when possible, suggest a direction rather than only saying that a change is wrong. Distinguish a blocking correctness or safety issue from an optional improvement. Reviewers should not request unrelated refactoring that expands the pull request without a clear need.

## Approval requirements

At least one approval from a teammate other than the pull request author is required before merging. The author cannot approve their own pull request, and automated checks do not count as human approval. If repository branch protection asks for additional reviewers for a particular area, follow that repository setting as well.

Approval means the reviewer considers the current diff acceptable for integration. If the author makes a substantial behavior change after approval, ask the reviewer to recheck it. Small edits that address a comment should still be visible in the final diff; the author should tell the reviewer when the requested change is ready to verify.

## Responding to review comments

For each comment, the author should either make the requested correction or reply with a reasoned explanation of the alternative. When a requested change is made, refer to the commit or updated lines and resolve the comment only when the reviewer can verify it. Do not mark a comment resolved merely to clear the discussion.

If feedback is unclear, ask a focused question before changing behavior. If reviewers disagree, summarize the competing concerns in the pull request and ask the code owner or maintainer responsible for that area to make a decision. Preserve a respectful discussion and focus on the code, not the person.

## Security and testing considerations

Look carefully at authentication boundaries, access checks, file paths, parsing, serialization, external calls, and logging. A test should not use real credentials or modify a shared database. For code that changes persisted data, verify rollback and failure behavior where practical. For configuration, ensure examples contain placeholders and that secrets remain outside version control.

Reviewers should inspect test quality, not just whether a green status is displayed. A useful test should fail if the relevant behavior regresses. Mock expensive models and external services unless the test is explicitly an integration or manual smoke test. Do not ask an author to run a costly or destructive check without agreeing on the environment first.

## Conflicting feedback and exceptions

When two reviewers request incompatible approaches, pause implementation of the disputed part and document both concerns. The code owner decides the repository convention; a security concern should be escalated to the security contact responsible for the sample environment. If a reviewer cannot complete review, find another qualified teammate rather than treating silence as approval.

There is no automatic emergency bypass described by this sample guide. For a time-sensitive production incident, coordinate with the incident owner and repository maintainer and use the approved incident procedure. Record what review and validation occurred. Do not silently merge around required checks.

## Conditions for merging

Merge only when the required independent approval is recorded, automated checks required by the repository pass, blocking review comments are resolved or explicitly agreed, and the final diff matches the reviewed change. If a check is intentionally skipped, the responsible maintainer should document why the risk is acceptable. Follow the merge strategy and branch cleanup guidance in `git_workflow.md`.
