---
id: rb-server-disk-full
title: Server disk space low or full
category: server
self_service: false
est_minutes: 25
keywords: [disk, disk space, full, storage, volume, free space, no space left, partition, logs, dysk]
---
## Symptoms
- Monitoring alert: free disk space below threshold (e.g. < 10 %).
- Applications fail to write files, databases stop, "No space left on device".

## Engineer steps
1. Confirm: Linux `df -h`, Windows `Get-PSDrive` / Explorer.
2. Find large items: `du -xh / --max-depth=2 | sort -h | tail -20` or TreeSize on Windows.
3. Usual suspects: application logs without rotation, temp files, old backups, core dumps.
4. Free space safely: compress or move old logs, clear temp; never delete database files.
5. Configure log rotation (`logrotate`) or retention to prevent recurrence.
6. If growth is legitimate, extend the virtual disk (vSphere) and the file system.

## Escalate when
- Disk is 100 % full on a production database or file server → P2.
- Space cannot be freed without application owner approval.

## Automation ideas
- Scheduled clean-up of known temp/log paths with retention rules.
- Forecast disk growth from monitoring data and open a ticket before the disk fills.
