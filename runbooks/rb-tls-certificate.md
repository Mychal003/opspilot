---
id: rb-tls-certificate
title: TLS certificate expired or about to expire
category: server
self_service: false
est_minutes: 30
keywords: [certificate, ssl, tls, https, expired, not secure, your connection is not private, cert, certyfikat]
---
## Symptoms
- Browsers show "Your connection is not private" / NET::ERR_CERT_DATE_INVALID.
- Monitoring alert: certificate expires in less than 14 days.

## Engineer steps
1. Confirm: `openssl s_client -connect <host>:443 -servername <host> | openssl x509 -noout -dates`.
2. Find where the certificate is installed (web server, load balancer, application gateway).
3. Request / renew the certificate (internal CA or public CA), including the full chain.
4. Install, reload the service, and verify the new expiry date from a client.

## Escalate when
- The certificate is already expired on a production service → P2.
- The certificate is managed by an external vendor.

## Automation ideas
- Daily certificate expiry scan of all HTTPS endpoints (OpsPilot TLS check) with tickets at 30/14/7 days.
- Automatic renewal (ACME) where the CA supports it.
