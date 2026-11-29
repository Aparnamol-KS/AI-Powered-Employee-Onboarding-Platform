# Sample Company First-Day Onboarding

> Fictional sample company content for the OnboardIQ demonstration. This is not an actual company policy.

This guide is the fictional Sample Company's starting point for a new employee. It explains first-day setup, access requests, equipment checks, introductions, and common onboarding problems. The exact work may differ by role. Your manager's role-specific checklist and the repository's current setup documentation take precedence where a detail is not covered here.

## Before the first day

Review the onboarding instructions already provided to you and note any account or equipment that has not arrived. Do not send passwords or identity documents in an ordinary email or support ticket. If a required item is missing, use the process below to request it; this guide does not promise an account-provisioning timeline or laptop model.

## First-day checklist

Start with the checklist for your role and review it with your manager. Confirm that you can access:

- The company identity account used for sign-in and multi-factor authentication.
- The team issue tracker used for assigned work.
- The internal documentation portal and Engineering Handbook.
- The source-code repository required by your role, if access is assigned for day one.
- The team calendar and communication channels needed for introductions and scheduled work.

Follow `security_policy.md` when setting up authentication. Use your own account; never borrow a teammate's session. If you cannot sign in, note the system name and the non-sensitive error shown. Do not include verification codes, passwords, recovery codes, or full session URLs in a support request.

## Access requests versus onboarding support

An **access request** asks for a new account, permission, or role in a system. Submit it in the Access Portal. Name the system, explain the work need, and select your manager as approver. Include the smallest permission scope that allows the assigned work. The manager reviews the business need; the system owner or support team may complete the grant.

An **onboarding support request** reports a blocked checklist step, missing setup instructions, or a problem with the onboarding process. Open it in the Help Portal and select the **Onboarding Support** queue. Include the checklist item, system name, what you tried, and the sanitized error or status. Do not use an onboarding support ticket as a substitute for the formal Access Portal approval.

For either process, keep the request identifier and check its status in the relevant portal. This sample guide does not define a standard approval time. If a blocked request prevents scheduled work, tell your manager so the first-week plan can be adjusted while access is pending.

## Equipment and workstation setup

Use the equipment assigned to you and follow the setup instructions that came with it. This fictional guide does not name a laptop model or describe an equipment-issuance entitlement. If equipment has not been assigned or a device is damaged, contact your manager and open a Help Portal request in the IT Support queue. Do not buy a replacement and assume it will be reimbursed; consult `expense_policy.md` before making a work purchase.

On an assigned device, complete the setup checklist: install approved updates, enable the required screen lock, confirm multi-factor authentication, and use the supported development setup in `python_setup.md` where relevant. Do not disable endpoint protection or install unapproved administrative tools to work around a setup error. Report a lost device or suspected compromise using `security_policy.md` immediately.

## Team introductions and first-week expectations

Your manager should introduce the people and channels needed to understand your role: your onboarding buddy if one is assigned, your immediate team, the work owner for your first task, and the support contacts relevant to your systems. Ask where the team keeps decisions, project documentation, and service ownership information. Record questions in the onboarding checklist so they are not lost between meetings.

During the first week, a typical sequence is:

1. Complete account and security setup and report blockers.
2. Read the team's onboarding documents and development standards.
3. Run the project locally and complete a small verification task.
4. Review the team's branch, pull request, and review workflow.
5. Meet the manager or buddy to check the plan and clarify priorities.

This is a suggested orientation sequence, not a productivity target. Role plans may put tasks in a different order. Ask your manager when instructions conflict or when a prerequisite is unavailable. Keep your first change small and use the normal review process.

## Common problems

- **Identity sign-in fails:** check that you are using your own assigned account and the correct sign-in method. Report the sanitized error through IT Support; never send a one-time code.
- **A system says access is denied:** submit or check an Access Portal request. Do not repeatedly retry with another person's account.
- **The account is not ready:** open a Help Portal ticket in Onboarding Support and tell your manager that the task is blocked. No fixed provisioning time is stated here.
- **Setup instructions appear outdated:** include the page title, the step that failed, and the version or error message in Onboarding Support. Do not change a shared guide without review.
- **You do not know which request queue to choose:** use Onboarding Support for a blocked onboarding step; use Access Portal for an actual permission grant; use Security Incident for suspected compromise.
- **The issue contains sensitive data:** stop before attaching it. Ask the support contact for an approved secure channel and share only the minimum required details.

## Escalation and follow-up

For routine sequencing and role expectations, ask your manager. For an unavailable manager, ask the team lead or designated onboarding buddy. For portal access problems, use the Help Portal's relevant queue. For a suspected security incident, use the reporting steps in the security guide rather than waiting for a routine onboarding response. Update your checklist when a blocker is resolved and tell the manager if the resolution changes your first-week plan.
