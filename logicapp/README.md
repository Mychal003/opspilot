# Azure setup (next step)

## 1. Deploy the API to Azure Container Apps

```bash
az login
az extension add --name containerapp --upgrade
az containerapp up \
  --name opspilot-api \
  --resource-group rg-opspilot \
  --location polandcentral \
  --source . \
  --ingress external --target-port 8000 \
  --env-vars LLM_BACKEND=anthropic RETRIEVER=bm25 \
             ANTHROPIC_API_KEY=<key> OPSPILOT_API_KEY=<random-string>
```

Check: `https://<app-url>/health` and `https://<app-url>/docs`.
(Better: store the keys as Container App secrets instead of plain env vars.)

## 2. Logic App (Consumption) – workflow

1. **Trigger**: *When a HTTP request is received* (for webhooks / tests), or
   *When a new email arrives* (Outlook) for a helpdesk mailbox.
2. **HTTP** action: `POST https://<app-url>/triage`, header `X-API-Key`, body = ticket JSON
   (`id`, `subject`, `body`, `reporter`, `source`).
3. **Parse JSON** on the response (generate the schema from a sample `/triage` response).
4. **Switch** on `action`:
   - `escalate` → *Post message in a chat or channel* (Teams) with priority, summary and
     `draft_reply` (the handover note);
   - `auto_resolve` → *Reply to email* with `draft_reply`;
   - `ignore` → nothing (or move the e-mail to a folder).
5. **Create item** in a SharePoint list `OpsPilot Tickets` (ID, category, priority, action,
   minutes saved, created) – this is the data source for Power Apps.

## 3. Power Apps (optional)

Canvas app on the SharePoint list: gallery of tickets filtered by action / priority,
detail screen with the draft, and a header with automation rate and minutes saved.
