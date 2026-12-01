---
id: rb-vm-high-cpu
title: High CPU or memory on a virtual machine (vSphere)
category: server
self_service: false
est_minutes: 30
keywords: [cpu, high cpu, memory, ram, slow server, performance, vm, virtual machine, vcenter, vsphere, load]
---
## Symptoms
- Monitoring alert: CPU > 90 % or memory > 90 % for a sustained period.
- Users report that a server-based application is very slow.

## Engineer steps
1. vCenter → VM → Monitor → Performance: CPU usage, CPU ready, memory ballooning.
2. High CPU ready on the host → host contention; consider vMotion to a less loaded host.
3. Inside the guest: `top` / Task Manager – which process consumes resources?
4. Known runaway process → restart it (see rb-server-stuck-process).
5. Legitimate growth → plan a vCPU / RAM increase in a maintenance window.

## Escalate when
- Production system unusable for many users → P2.
- The whole ESXi host or cluster is saturated → infrastructure team.

## Automation ideas
- Attach top processes and vCenter metrics to the alert ticket automatically.
- Right-sizing report: VMs over- or under-provisioned in the last 30 days.
