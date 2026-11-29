# OnboardIQ Retrieval Evaluation V2 Audit

## Scope and method

This audit checks the 30 V1 questions against the current ten Markdown documents. Classification is based on whether the cited document explicitly supports enough information to answer the entire question. A related topic alone is not treated as support. No retrieval run or LLM review was used. The existing retrieval results and manual passage labels were consulted only as historical V1 artifacts; they were produced against the earlier document collection and do not establish V2 answerability or passage quality.

The evaluator's existing JSON schema has a boolean `answerable` field and requires a source filename for `true` and `null` for `false`. The proposal preserves those fields and adds `audit_classification` and `audit_reason` for review. There are no partially answerable questions among the audited 30. If a future case asks for several facts and only some are documented, the evaluator-compatible representation should be `answerable: false`, `expected_source: null`, and an explicit partial-support explanation in its audit notes.

## Audit of the original 30 questions

| ID | Revised classification | Expected source | Supporting section | Audit note |
|---|---|---|---|---|
| `git-feature-branch` | Answerable | `git_workflow.md` | Branches | Feature branch pattern and starting point are explicit. |
| `python-install-dependencies` | Answerable | `python_setup.md` | Create or synchronize the local environment | `uv sync` is the documented install/sync command. |
| `pull-request-approvals` | Answerable | `code_review.md` | Approval requirements | At least one approval from a teammate other than the author is required. |
| `planned-leave-request` | Answerable | `leave_attendance.md` | Request planned leave | People Portal, dates, handoff, status, and approval are explicit. Clarified five-working-day advice is a preference. |
| `onboarding-account-help` | Answerable | `employee_onboarding.md` | Access requests versus onboarding support; Common problems | A blocked onboarding step uses Help Portal → Onboarding Support; a permission grant uses Access Portal. |
| `git-commit-summary` | Answerable | `git_workflow.md` | Commits | Small coherent commits with concise imperative summaries are documented. |
| `git-pull-request-details` | Answerable | `git_workflow.md` | Pull requests | Purpose, summary, checks actually run, and tracker link where available are supported. |
| `git-cleanup-after-merge` | Answerable | `git_workflow.md` | Hotfixes and branch cleanup | Delete remote and local topic branches after merge, subject to the stated safety checks. |
| `review-self-approval` | Answerable | `code_review.md` | Approval requirements | The author cannot provide the required independent approval. |
| `review-respond-to-comments` | Answerable | `code_review.md` | Responding to review comments | Make the requested change or explain the reason; resolve comments only when verifiable. |
| `review-merge-conditions` | Answerable | `code_review.md` | Conditions for merging | Approval, comment status, required checks, and intended target are covered. |
| `python-supported-version` | Answerable | `python_setup.md` | Supported Python version | Python 3.12 is the current target. |
| `python-isolated-packages` | Answerable | `python_setup.md` | Create or synchronize the local environment | Project dependencies belong in `.venv`, not system Python. |
| `python-run-tests` | Answerable | `python_setup.md` | Run backend tests | The documented command is `uv run pytest -v`. |
| `leave-request-notice` | Answerable | `leave_attendance.md` | Request planned leave | Preferably five working days ahead, explicitly a planning preference rather than a deadline. |
| `leave-unexpected-absence` | Answerable | `leave_attendance.md` | Unexpected absence | Notify the manager or designated backup; record the absence on return when able. |
| `leave-attendance-recording` | Answerable | `leave_attendance.md` | Attendance and working schedule | Record normal attendance in the People Portal by the end of each workday. |
| `leave-holiday-calendar` | Answerable | `leave_attendance.md` | Holidays | The People Portal calendar gives team-observed dates; pay treatment is not stated. |
| `onboarding-first-day-accounts` | Answerable | `employee_onboarding.md` | First-day checklist | The revised expected information includes the full list of account, tracker, docs, conditional repository, calendar, and communication access. |
| `onboarding-access-request-details` | Answerable | `employee_onboarding.md` | Access requests versus onboarding support | System, work need, manager approver, and smallest needed permission scope are explicit. |
| `parental-leave-days` | Unanswerable | — | `leave_attendance.md`, Categories and what this guide does not specify | No paid parental-leave entitlement or number of days is given. |
| `expense-reimbursement` | **Answerable (changed)** | `expense_policy.md` | Submit an expense report; Approval workflow; Reimbursement and rejected expenses | The new guide provides a submission and review process and a next-cycle reimbursement statement, without a guaranteed payment date. Its type is changed from `hard_negative` to `direct` to satisfy the evaluator's rule for answerable questions. |
| `annual-leave-allowance` | Unanswerable | — | `leave_attendance.md`, Categories and what this guide does not specify | No annual leave allowance is stated. |
| `leave-carryover` | Unanswerable | — | `leave_attendance.md`, Categories and what this guide does not specify | No carryover rule is stated. |
| `absence-medical-documentation` | Unanswerable | — | `leave_attendance.md`, Unexpected absence | The guide explicitly does not specify a doctor's-note requirement. |
| `access-request-response-time` | Unanswerable | — | `employee_onboarding.md`, Access requests versus onboarding support | Submission is described, but no approval duration is promised. |
| `vpn-hostname` | Unanswerable | — | `remote_work_policy.md`, Workspace and equipment; `python_setup.md` | Remote collaboration guidance does not provide a VPN hostname or configuration. |
| `company-laptop-provisioning` | Unanswerable | — | `employee_onboarding.md`, Before the first day; Equipment and workstation setup | No model or equipment-issuance entitlement is specified. |
| `holiday-pay-status` | Unanswerable | — | `leave_attendance.md`, Holidays | The calendar identifies dates, not whether those dates are paid. |
| `onboarding-account-ready-time` | Unanswerable | — | `employee_onboarding.md`, Access requests versus onboarding support; Common problems | No account-provisioning timeline is stated. |

## Changes to V1 expectations

The V1 wording and IDs are retained. Twelve cases have revised expected information; one of those also changes classification and source. All changes are described in the JSON `audit_reason` field.

| ID | Change and reason |
|---|---|
| `planned-leave-request` | Clarifies People Portal terminology, handoff/status steps, and the qualified five-working-day preference. |
| `onboarding-account-help` | Distinguishes onboarding support from an actual access grant and adds manager notification when blocked. |
| `git-cleanup-after-merge` | Adds remote/local cleanup and the conditions not to delete a branch. |
| `git-pull-request-details` | Adds purpose and tracker link where available while keeping checks limited to those actually run. |
| `review-respond-to-comments` | Clarifies that the author may make the change or explain the reasoning and that resolution should be verifiable. |
| `review-merge-conditions` | States the independent approval, intended target, comment, and required-check conditions together. |
| `leave-request-notice` | Uses the document's exact unit, working days, and preserves the non-binding preference caveat. |
| `leave-unexpected-absence` | Adds the backup contact and later portal record/correction steps. |
| `leave-holiday-calendar` | Clarifies that team calendars may differ and that pay treatment is not established. |
| `onboarding-first-day-accounts` | Adds the conditional source repository and team calendar/communication access from the expanded checklist. |
| `onboarding-access-request-details` | Adds least-privilege scope to the system, work-need, and manager-approver details. |
| `expense-reimbursement` | Changes from unanswerable to answerable, source from `null` to `expense_policy.md`, and question type from `hard_negative` to `direct`; reimbursement is documented, but an exact payment date is not. |

Only `expense-reimbursement` changes its expected source. No previously answerable question becomes unanswerable, and none is partially answerable. The nine remaining unanswerable cases are the other original negatives listed above; their requested facts are absent or explicitly out of scope in the documents.

## Additional questions for newly covered topics

These 16 cases are marked `question_group: new_topics` in the proposed JSON so the original audit group remains easy to identify.

| ID | Type | Classification | Expected source | Coverage |
|---|---|---|---|---|
| `v2-security-password-storage` | direct | Answerable | `security_policy.md` | Approved password storage and prohibited locations. |
| `v2-security-unexpected-mfa` | paraphrase | Answerable | `security_policy.md` | Deny and report an unsolicited MFA prompt. |
| `v2-security-unclear-classification` | low lexical overlap | Answerable | `security_policy.md` | Treat unclear classification as confidential. |
| `v2-security-contact-email` | hard negative | Unanswerable | — | No reporting email address is supplied; the supported route is a portal queue. |
| `v2-remote-collaboration-window` | direct | Answerable | `remote_work_policy.md` | Shared work window and local-time qualification. |
| `v2-remote-handoff-details` | low lexical overlap | Answerable | `remote_work_policy.md` | Information needed for asynchronous handoff. |
| `v2-remote-home-office-allowance` | hard negative | Unanswerable | — | Home-office allowance is explicitly unspecified. |
| `v2-expense-advance-approval` | direct | Answerable | `expense_policy.md` | Purchase categories and amount threshold requiring advance written approval. |
| `v2-expense-submission-window` | paraphrase | Answerable | `expense_policy.md` | Reporting window and receipt requirement. |
| `v2-expense-payment-timing` | paraphrase | Answerable | `expense_policy.md` | Next scheduled cycle, with no guaranteed date. |
| `v2-growth-review-cycle` | direct | Answerable | `performance_reviews.md` | June and December review cycle, qualified by current portal dates. |
| `v2-growth-self-assessment` | paraphrase | Answerable | `performance_reviews.md` | Self-assessment topics and due-date source. |
| `v2-performance-raise-formula` | hard negative | Unanswerable | — | Compensation decisions and formulas are explicitly outside the guide. |
| `v2-engineering-test-expectations` | direct | Answerable | `engineering_standards.md` | Success/failure coverage, isolation, and mocks. |
| `v2-engineering-schema-change-safety` | low lexical overlap | Answerable | `engineering_standards.md` | Reviewed migration plan and isolated tests. |
| `v2-engineering-route-schema-separation` | direct | Answerable | `engineering_standards.md` | Route, schema, and database-model folder responsibilities. |

## Counts and review notes

- Original questions audited: **30**.
- Changed from unanswerable to answerable: **1** (`expense-reimbursement`).
- Changed from answerable to unanswerable: **0**.
- Partially answerable: **0**.
- Original questions with expected information changed: **12**.
- Original questions with expected source changed: **1**.
- Additional questions: **16** (13 answerable, 3 unanswerable).
- Proposed V2 total: **46** questions — **34 answerable**, **12 unanswerable**, **0 partially answerable**.

The facts and expected answers above are drawn from the named document sections. The sample policies themselves are fictional demonstration content. The expected-source field is intentionally a single primary file to match the current evaluator; the source hits and passage sufficiency of those files must still be checked in a later evaluation. The new expense document makes the old V1 run's expense negative stale. V1 retrieval results and manual labels should remain historical and should not be presented as V2 measurements.

No V1 cases, results, manual reviews, documents, retrieval code, vector index, dependencies, or database data were changed in preparing this proposal.
