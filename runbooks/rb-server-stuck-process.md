---
id: rb-server-stuck-process
title: Service or process hangs on a server
category: server
self_service: false
est_minutes: 20
keywords: [hang, hung, stuck, frozen, not responding, process, service, restart, timeout, zawieszony, nie odpowiada]
---
## Symptoms
- An application or service stops responding but the server itself is reachable (ping works).
- Health check or HTTP check times out; the process is still running but does no work.

## Engineer steps
1. Confirm the server is up (`ping`, RDP/SSH) and the port is open but not answering.
2. Linux: `systemctl status <service>`, `ps -eo pid,stat,etime,cmd | grep <name>`,
   `journalctl -u <service> --since "-30 min"`. Windows: Services console / `Get-Service`, Event Viewer.
3. Check resources: CPU, memory, disk space (a full disk often causes hangs – see rb-server-disk-full).
4. Collect evidence before restarting (logs, thread dump if available).
5. Restart the service: `systemctl restart <service>` / `Restart-Service <name>`.
6. Verify recovery with the health check and inform affected users.

## Escalate when
- The service hangs again within 24 hours (root cause needed – application team).
- The restart fails or the server is unreachable.

## Automation ideas
- Watchdog that detects a stuck process (no progress / health check failing) and restarts it
  automatically, then opens an informational ticket with the collected logs.
- Track restart count per service – repeated restarts trigger a problem ticket.
