# Azure, Logic Apps and Power Apps setup

Target flow:

```
e-mail with "[OPS]" in the subject ─┐
HTTP request (webhooks, tests) ─────┴─► Logic App ──► OpsPilot API (Azure Container Apps)
                                              │
                         ┌────────────────────┼────────────────────┐
                    escalate             auto_resolve            ignore
                 Teams message         reply e-mail with        (nothing)
                 with handover note    self-service steps
                                              │
                               new row in Dataverse table ──► Power Apps console
```

## Step 1 – Build the image and deploy the API (≈ 30 min)

Azure for Students does not allow cloud image builds (ACR Tasks), so the image is built by
**GitHub Actions** (`.github/workflows/ci.yml`): every push to `main` runs the tests and publishes
`ghcr.io/mychal003/opspilot` to GitHub Container Registry. Azure only pulls it.

1. Push the repository (with `.github/workflows/ci.yml`) and wait until the **Actions** tab shows
   a green run (tests + image).
2. GitHub → your profile → **Packages** → `opspilot` → Package settings → *Change visibility* →
   **Public** (Azure can then pull it without credentials; the image contains no secrets).
3. Install Azure CLI: `winget install -e --id Microsoft.AzureCLI`, then open a **new** terminal.
4. `az login` (pick the Azure for Students subscription).
5. From the project root: `.\deploy\deploy.ps1`
   - If PowerShell blocks the script: `Set-ExecutionPolicy -Scope Process Bypass`
   - If the region is not allowed for your subscription (`RequestDisallowedByAzure`), run
     `.\deploy\deploy.ps1 -Location swedencentral` (or `westeurope`, `northeurope`).
6. Save the printed **API URL** and **API key**. Open `<API URL>/docs` in a browser.

Deploying a newer version later (tag = commit SHA from the Actions run):
`az containerapp update -n opspilot-api -g rg-opspilot --image ghcr.io/mychal003/opspilot:<sha>`

Costs: Container Apps scale to zero and have a monthly free grant, GitHub Container Registry is
free for public images. Delete everything when no longer needed: `az group delete -n rg-opspilot`.

## Step 2 – Dataverse table (Power Apps, ≈ 10 min)

make.powerapps.com → your **developer environment** → Tables → New table → *OpsPilot Ticket*.
Primary column: **Ticket ID**. Add columns (all *Single line of text* unless noted):

| Column | Type |
|---|---|
| Subject | Text |
| Reporter | Text |
| Category | Text |
| Priority | Text |
| Action | Text |
| Summary | Multiple lines of text |
| Draft | Multiple lines of text |
| Confidence | Decimal |
| Minutes saved | Whole number |

## Step 3 – Logic App (Consumption, ≈ 45 min)

Azure Portal → Create a resource → **Logic App** → plan **Consumption**, resource group
`rg-opspilot`, same region as the API. Open the designer and build:

1. **Trigger – When a new email arrives (V3)** (Office 365 Outlook, sign in with your PWr
   account). Set **Subject Filter = `[OPS]`** – very important, otherwise the flow would triage
   (and auto-reply to) every e-mail in your inbox. Test only with e-mails you send to yourself.
2. **Html to text** (Content Conversion) on the e-mail *Body*.
3. **HTTP** action
   - Method `POST`, URI `<API URL>/triage`
   - Headers: `X-API-Key: <API key>`, `Content-Type: application/json`
   - Body (expressions in `@{...}`):
     ```json
     {
       "id": "@{triggerBody()?['internetMessageId']}",
       "source": "email",
       "reporter": "@{triggerBody()?['from']}",
       "subject": "@{triggerBody()?['subject']}",
       "body": "@{body('Html_to_text')}"
     }
     ```
4. **Parse JSON** – Content: *Body* of the HTTP action. Schema: *Use sample payload to generate
   schema* → paste `logicapp/sample-triage-response.json`.
5. **Add a new row** (Microsoft Dataverse) → table *OpsPilot Ticket*, map the fields from Parse JSON.
6. **Switch** on `action`:
   - case `escalate` → **Post message in a chat or channel** (Microsoft Teams, *Flow bot* → *Chat
     with Flow bot*, recipient: you). Message: priority, summary and `draft_reply`.
     If Teams is blocked for your account, use **Send an email (V2)** to yourself instead.
   - case `auto_resolve` → **Reply to email (V3)** with `draft_reply`.
   - case `ignore` → no action.

Test: send yourself an e-mail with subject `[OPS] VPN keeps disconnecting` and a short
description. Check Logic App → *Runs history* (every step is visible with inputs/outputs).
Then try `[OPS] Disk full on srv-erp01` (should escalate) and a spam-like message (ignored).

Export the workflow for the repository: Logic App → *Logic app code view* → copy into
`logicapp/workflow.json` (remove the API key first – keep it out of git).

## Step 4 – Power Apps console (≈ 1–2 h)

make.powerapps.com → Create → **Start with data** → table *OpsPilot Ticket* (canvas app):
- Gallery: Ticket ID, Subject, Priority, Action; filter buttons *Escalated / Auto-resolved*.
- Detail screen: Summary and Draft.
- Header labels: automation rate and total minutes saved, e.g.
  `Sum(Filter('OpsPilot Tickets', Action <> "escalate"), 'Minutes saved')`.

Take screenshots of the Logic App run history and the Power App for the README.
