---
id: rb-switch-port-down
title: Switch port down or flapping (Cisco)
category: network
self_service: false
est_minutes: 30
keywords: [switch, port, interface, link down, flapping, cisco, ethernet, network cable, no network, err-disabled]
---
## Symptoms
- A wired PC, printer or AP has no network; link LED is off.
- Monitoring alert: interface down / interface flapping on a switch.

## Engineer steps
1. Find the port: `show mac address-table address <mac>` or the CDP/LLDP neighbour.
2. `show interfaces status` – look for `notconnect`, `err-disabled`, wrong VLAN.
3. `show interfaces <if>` – CRC errors and input errors suggest a bad cable.
4. `show logging | include <if>` – flapping, port-security or BPDU guard events.
5. Err-disabled: fix the cause, then `shutdown` / `no shutdown` on the interface.
6. Check the VLAN matches the documented assignment (`show running-config interface <if>`).

## Escalate when
- An uplink / trunk port or a whole switch is down (many users) → P1/P2.
- Port-security violation that could indicate an unauthorised device → security team.

## Automation ideas
- Collect `show` command output automatically when the alert fires and attach it to the ticket.
- Weekly report of ports with growing CRC errors (cable replacement before failure).
