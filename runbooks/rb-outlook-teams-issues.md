---
id: rb-outlook-teams-issues
title: Outlook or Teams not syncing or crashing
category: application
self_service: true
est_minutes: 15
keywords: [outlook, teams, email not syncing, calendar, crash, cache, mailbox, meeting, office, nie działa outlook]
---
## Symptoms
- Outlook shows "Disconnected" / "Trying to connect", new mails do not arrive.
- Teams shows a blank window, does not load chats, or crashes on start.

## User self-service steps
1. Check the service status page (`https://status.corp.example`) – a known outage needs no ticket.
2. Outlook: File → Account Settings → check you are online; restart Outlook.
3. Teams: right-click the tray icon → Quit, then start again.
4. Teams cache reset: quit Teams, delete the content of `%appdata%\Microsoft\Teams` (classic)
   or reset the app in Settings → Apps (new Teams), start Teams again.
5. Use Outlook / Teams on the web as a workaround.

## Engineer steps
1. Check Microsoft 365 service health for the tenant.
2. Outlook profile repair or a new profile; check mailbox size quota.

## Escalate when
- Many users affected → Microsoft 365 incident, P2.

## Automation ideas
- Auto-reply with self-service steps plus the current service health status.
