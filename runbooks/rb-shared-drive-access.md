---
id: rb-shared-drive-access
title: Access request to a shared drive, folder or group
category: access
self_service: false
est_minutes: 15
keywords: [access, permission, shared drive, share, folder, access denied, group, sharepoint, uprawnienia, dostęp]
---
## Symptoms
- "Access denied" to a network share or SharePoint site.
- New employee or team change needs access to a team folder.

## Engineer steps
1. Identify the resource and its owner (share path / site URL).
2. Access must be approved by the data owner or the user's manager – request approval.
3. Add the user to the correct security group (not directly to the folder ACL).
4. Ask the user to sign out and in again (group membership is refreshed at logon).

## Escalate when
- Request for confidential data (HR, finance) – requires explicit owner approval.
- The share is unreachable for everyone (not a permission problem – see rb-dns-resolution or
  rb-server-stuck-process).

## Automation ideas
- Approval workflow (Power Automate / Logic Apps): request → owner approves in Teams →
  user added to the group automatically.
