# Sample Company Security and Information Handling Guide

> Fictional sample company content for the OnboardIQ demonstration. This is not an actual company policy.

This fictional guide describes baseline security habits for Sample Company demonstration work. Follow system-specific instructions when they are stricter. It does not define legal or regulatory obligations. If a rule is unclear, pause the risky action and ask the security contact through the approved internal channel.

## Passwords and account recovery

Use a unique passphrase for each work account. Store it only in the password manager approved for the Sample Company environment. Do not reuse a personal password, share a password with a teammate, or place a credential in source code, tickets, chat, screenshots, shell history, or a document. Support staff should not ask you to send a password or one-time authentication code.

If a site reports that a password is weak or exposed, change it through that site's trusted sign-in page and update the password manager entry. Do not follow a password-reset link from an unexpected message; navigate to the known sign-in page or ask IT Support. If you think a password was disclosed, report a security incident promptly, then follow the security contact's instructions for resetting the affected account and any reused credentials.

Recovery codes are equivalent to account credentials. Keep them in the approved secure storage location, not beside the device or in a shared team folder. Never ask a coworker to authenticate as you.

## Multi-factor authentication

Enable multi-factor authentication (MFA) on work accounts when the service offers or requires it. Register a supported authenticator or security key using the service's normal setup flow. Keep a recovery method available as described by the account owner, but do not put recovery codes in the same place as an unlocked device.

Approve only sign-in prompts you initiated. If an unexpected prompt arrives, deny it and report the event through the Help Portal's Security Incident queue. Repeated prompts may indicate someone is trying to access the account; do not approve one simply to make notifications stop. If you replace or lose an authenticator device, use the service's recovery process and contact IT Support if access cannot be restored.

## Phishing and suspicious requests

Phishing can arrive by email, chat, shared document, QR code, or a phone call. Be cautious when a message creates urgency, requests a password or payment, asks you to move a conversation to a personal account, or links to a look-alike sign-in page. Verify unusual requests using a known company channel, not contact details supplied only in the suspicious message.

Do not open an unexpected attachment or enable macros to view a document. If you clicked a link but did not enter information, report what happened and follow the security contact's advice. If you entered a password, approved an unexpected MFA prompt, downloaded a file, or shared information, report it immediately. Preserve the message if safe to do so; do not forward it broadly or delete evidence before the security contact responds.

## Device and workstation security

Use the assigned, managed device for company work unless an approved exception says otherwise. Keep operating-system and browser updates current through the device's supported update mechanism. Lock the screen when stepping away, use a strong device sign-in method, and keep the device physically secured in shared spaces. Do not disable endpoint protection, firewall settings, or device-management controls to fix a local issue.

Install software only from an approved source and request elevated permissions when the task genuinely requires them. Do not store work files on a personal device or unapproved removable drive. If a device is lost, stolen, damaged, or may have been accessed by someone else, report it through the Security Incident queue and tell your manager. Do not wait to determine whether data was copied before reporting a plausible exposure.

When using a shared or borrowed computer, do not sign in to company systems unless the environment is approved for that purpose. If an approved shared workstation is used, sign out of each application and remove any temporary local files when finished.

## Information classification

Use the following simple labels when deciding how to handle Sample Company demonstration information:

| Class | Examples | Handling |
| --- | --- | --- |
| Public | Material explicitly approved for public release | May be shared outside the company after confirming it is the approved public version. |
| Internal | Routine team procedures and non-sensitive project notes | Share only with people who need it for work; use company-managed storage. |
| Confidential | Employee details, non-public plans, customer or partner information | Restrict access to the people and systems approved for that work; verify recipients before sharing. |
| Restricted | Credentials, recovery codes, private keys, or highly sensitive records | Do not place in ordinary tickets, chat, source control, or general document storage. Use the specifically approved secret or secure-record system. |

If a file's classification is not clear, treat it as confidential until the owner clarifies it. A document's filename or storage location does not make its contents safe to share.

## Handling confidential information and sharing files

Use the smallest amount of information needed to complete the task. Before sharing a document, verify its recipients, access scope, and link permissions. Prefer a company-managed document link with named recipients over an unrestricted link. Remove access when it is no longer needed, following the system owner's process.

Do not paste confidential or restricted content into a public issue, personal cloud drive, public AI service, or unapproved external tool. For a support request, describe the problem without including the secret itself. When a sample is necessary, replace real names, identifiers, and values with fictional examples. Check screenshots for browser tabs, notifications, credentials, and personal data before attaching them.

If you must transfer a work file to another internal team, use the approved shared workspace and confirm that the receiving team is authorized. Do not use personal email or consumer file-sharing services as a workaround for a blocked permission. Request access through the Access Portal instead.

## Reporting a security incident

Report suspected security incidents promptly, including a lost device, exposed credential, unexpected MFA approval, misdirected confidential file, suspicious download, or unusual access to a work account. Open a ticket in the Help Portal and select the **Security Incident** queue. Include when you noticed the event, the system or data involved, actions already taken, and a safe way to contact you. Do not include passwords, authentication codes, private keys, or unnecessary personal data.

If the Help Portal is unavailable, use the security contact or alternate incident channel listed in the internal security directory. Tell your manager when the incident may affect assigned work, but do not post sensitive details in a broad team channel. Preserve relevant messages and timestamps when safe; do not investigate by accessing someone else's account or deleting files.

After submitting a report, follow the security contact's instructions. They may ask you to disconnect a device, reset a credential, preserve logs, or pause a workflow. Record the steps you took and their approximate times. Do not promise that an incident is resolved until the responsible contact confirms the follow-up needed.

## Exceptions and questions

If a legitimate task appears to require an unapproved tool or a broader data share, stop before sending the information. Ask the system owner or security contact for an approved alternative. Exceptions should identify the business need, data involved, people or systems in scope, and an expiration or review point. Do not treat a previous exception for a different task as blanket approval.
