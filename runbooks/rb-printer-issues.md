---
id: rb-printer-issues
title: Printer not printing or print jobs stuck
category: hardware
self_service: true
est_minutes: 15
keywords: [printer, print, printing, queue, toner, paper jam, scanner, drukarka, nie drukuje]
---
## Symptoms
- Documents stay in the print queue, printer shows offline, or prints are faded / jammed.

## User self-service steps
1. Check the printer display for paper jams, empty trays or low toner.
2. Open "Printers & scanners", select the printer → "Open queue" → cancel stuck jobs.
3. Turn the printer off and on, wait until it is ready, print a test page.
4. Use the "Follow-me" queue to print from any other printer on the floor.

## Engineer steps
1. Check the printer is reachable (`ping`, web interface) and on the correct VLAN.
2. Restart the print spooler on the print server if many queues are stuck.
3. Reinstall the driver / re-map the printer for the user if only one PC is affected.

## Escalate when
- Hardware fault (error code, mechanical noise) → vendor service call.
- All printers on the print server are affected → server issue, P2.

## Automation ideas
- Toner level monitoring with automatic supply orders.
