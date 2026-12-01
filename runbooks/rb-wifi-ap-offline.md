---
id: rb-wifi-ap-offline
title: Wi-Fi access point offline (Meraki)
category: network
self_service: false
est_minutes: 30
keywords: [wifi, wi-fi, wireless, access point, ap, meraki, stopped reporting, no signal, brak wifi]
---
## Symptoms
- Meraki alert "access point went down / stopped reporting".
- Users in one area of the building report no Wi-Fi or a very weak signal.

## Engineer steps
1. Meraki Dashboard → Wireless → Access points: check status, last seen time and uplink.
2. Check the switch port the AP is connected to (see rb-switch-port-down): link, PoE power, errors.
3. Check if neighbouring APs are also offline → likely a switch or uplink problem, not the AP.
4. Power-cycle the AP via PoE (`shutdown` / `no shutdown` on the port, or Meraki "Reboot").
5. If the AP does not come back, request on-site check (cable, AP hardware) and RMA if needed.

## Escalate when
- More than one AP or a whole floor is down.
- The switch feeding the APs is unreachable.

## Automation ideas
- Meraki webhook → OpsPilot → automatic ticket with switch-port diagnostics attached.
- Auto-close if the AP reports again within 10 minutes (transient), but keep it for trend analysis.
