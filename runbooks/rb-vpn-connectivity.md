---
id: rb-vpn-connectivity
title: VPN connection fails or keeps dropping
category: network
self_service: true
est_minutes: 15
keywords: [vpn, anyconnect, globalprotect, remote, home office, tunnel, disconnects, praca zdalna]
---
## Symptoms
- VPN client cannot connect, hangs on "Connecting..." or disconnects every few minutes.
- Internal sites and shared drives are unreachable from home, while the internet works.

## User self-service steps
1. Check that the internet connection works without VPN (open any public website).
2. Fully quit the VPN client (also from the system tray) and start it again.
3. Make sure the correct gateway is selected (e.g. `vpn-eu.corp.example`).
4. Restart the laptop – pending Windows updates often break the VPN adapter.
5. If you use a hotel / public Wi-Fi, open any website first to accept the captive portal.
6. Try a phone hotspot to rule out a home router problem.

## Engineer steps
1. Check the VPN gateway health and licence usage in the monitoring tool.
2. Look up the user's session in the gateway logs (authentication failures vs. tunnel drops).
3. Verify the user's account is not locked and MFA is registered.
4. If many users are affected at once, treat as a P1/P2 gateway incident.

## Escalate when
- More than 5 users report VPN problems within 30 minutes.
- Gateway shows high CPU or licence exhaustion.

## Automation ideas
- Synthetic VPN login probe every 5 minutes with an alert on failure.
- Auto-reply with these self-service steps for single-user tickets.
