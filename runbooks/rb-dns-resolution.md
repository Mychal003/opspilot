---
id: rb-dns-resolution
title: Hostname does not resolve (DNS issue)
category: network
self_service: false
est_minutes: 20
keywords: [dns, nslookup, resolve, name resolution, cannot find server, host not found, could not resolve]
---
## Symptoms
- "Server not found", "could not resolve host", or an application cannot reach a server by name,
  while the IP address works.

## Engineer steps
1. Reproduce: `nslookup <host>` and `nslookup <host> <dns-server-ip>` against each internal DNS server.
2. Compare with the IP: `ping <ip>` / `Test-NetConnection <ip> -Port <port>`.
3. On the client: `ipconfig /all` (correct DNS servers?), then `ipconfig /flushdns`.
4. Check the DNS zone for a missing / stale A or CNAME record and recent changes.
5. Check DNS server health (service running, replication between domain controllers).

## Escalate when
- Several hosts or all users fail to resolve names → DNS server outage, P1.
- A record was changed recently by another team – coordinate before reverting.

## Automation ideas
- Scheduled resolution check of critical hostnames against every DNS server.
- Diagnostics step in OpsPilot: DNS check runs automatically before a human looks at the ticket.
