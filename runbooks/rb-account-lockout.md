---
id: rb-account-lockout
title: Account locked out or password expired
category: access
self_service: true
est_minutes: 10
keywords: [password, locked, lockout, account locked, expired, reset, mfa, login, sign in, hasło, zablokowane konto]
---
## Symptoms
- "Your account has been locked" or "Your password has expired" at sign-in.
- Repeated authentication prompts in Outlook / Teams after a password change.

## User self-service steps
1. Use the self-service password reset portal (`https://passwordreset.corp.example`) –
   you will be asked to confirm your identity with MFA.
2. After the reset, wait 15 minutes and lock/unlock your laptop while connected to the
   office network or VPN so the new password is cached.
3. Update the password on your phone (mail app, Wi-Fi profile) – old passwords on mobile
   devices are the most common cause of repeated lockouts.

## Engineer steps
1. Verify identity before any manual reset (call-back or manager confirmation).
2. Check the lockout source (domain controller security log, event 4740) for repeated lockouts.
3. Unlock the account, never send a password by e-mail.

## Escalate when
- Many accounts are locked at the same time (possible password-spraying attack) → security, P1.
- Privileged / admin accounts.

## Automation ideas
- Auto-reply with the self-service steps; measure how many tickets close without an engineer.
