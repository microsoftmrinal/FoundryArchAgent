# Azure Architecture Diagram Agent — Foundry Deployment Guide

## Complete Step-by-Step: From Zero to Production

This document describes every step taken to migrate the Azure Architecture Diagram Agent from Copilot Studio to Azure AI Foundry, including manual instructions for each step.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Prerequisites](#2-prerequisites)
3. [Step 1: Deploy the Backend (Container App)](#step-1-deploy-the-backend-container-app)
4. [Step 2: Create Azure AI Services Account](#step-2-create-azure-ai-services-account-with-project-management)
5. [Step 3: Enable Project Management](#step-3-enable-project-management-on-ai-services)
6. [Step 4: Deploy gpt-4o Model](#step-4-deploy-gpt-4o-model)
7. [Step 5: Create Foundry Project](#step-5-create-foundry-project-under-ai-services)
8. [Step 6: Grant RBAC Permissions](#step-6-grant-rbac-permissions)
9. [Step 7: Create the Foundry Agent with OpenAPI Tool](#step-7-create-the-foundry-agent-with-openapi-tool)
10. [Step 8: Test the Agent](#step-8-test-the-agent)
11. [Step 9: Deploy to Production](#step-9-deploy-to-production)
12. [Step 10: Ongoing Operations](#step-10-ongoing-operations)
13. [Troubleshooting](#troubleshooting)
14. [Resources Created Summary](#resources-created-summary)

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│               Azure AI Foundry (New)                     │
│  ┌────────────────────────────────────────────────┐      │
│  │  AI Services: ai-foundry-archdiag              │      │
│  │  Project:     arch-diagram-agent               │      │
│  │  Agent:       Azure Architecture Diagram Gen.  │      │
│  │  Model:       gpt-4o                           │      │
│  │  Tool:        OpenAPI → /chat endpoint         │      │
│  └────────────────────┬───────────────────────────┘      │
│                       │ POST /chat                        │
└───────────────────────┼───────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│         Azure Container App: diagram-api (Existing)      │
│  ┌──────────────┐   ┌──────────────┐  ┌──────────────┐  │
│  │ FastAPI       │──▶│ Azure OpenAI │  │ Blob Storage │  │
│  │ /chat         │   │ gpt-4o       │  │ (diagrams)   │  │
│  │ /generate     │   │ (text→JSON)  │  │              │  │
│  └──────────────┘   └──────────────┘  └──────────────┘  │
│         │                                                 │
│         ▼                                                 │
│  ┌──────────────┐                                         │
│  │ diagrams lib │ → PNG, DOT, DRAWIO files                │
│  └──────────────┘                                         │
└─────────────────────────────────────────────────────────┘
```

**What changed from Copilot Studio:**
| Layer | Copilot Studio | Azure AI Foundry |
|-------|----------------|-------------------|
| Agent runtime | Power Platform | Azure AI Foundry Agent Service |
| Tool calling | Custom Connector | OpenAPI tool (upload spec) |
| Knowledge | Uploaded .md files | File upload or Azure AI Search |
| Instructions | Copilot Studio "Instructions" | System prompt in Agent config |
| Topics/Flows | Topic → Question → Action → Message | Not needed — LLM handles routing |
| Backend API | Container App (unchanged) | Container App (**unchanged**) |

---

## 2. Prerequisites

- **Azure subscription** with Contributor access
- **Azure CLI** installed (`az --version` ≥ 2.60)
- **Python 3.10+** with pip
- **Git** installed
- Logged in to Azure CLI: `az login`

### Python packages needed for agent creation:
```bash
pip install azure-ai-projects azure-ai-agents azure-identity
```

---

## Step 1: Deploy the Backend (Container App)

> **If you already have the Container App running, skip to [Step 2](#step-2-create-azure-ai-services-account-with-project-management).**

The backend is a FastAPI app that accepts plain text, calls Azure OpenAI to parse it, generates architecture diagrams, and returns download links.

### 1.1 Run the automated deployment script

```powershell
# From the repository root
.\deploy.ps1
```

This creates:
| Resource | Name | Purpose |
|----------|------|---------|
| Resource Group | `rg-arch-diagrams` | All resources |
| Container Registry | `acrarchdiagrams` | Docker images |
| Container App | `diagram-api` | FastAPI backend |
| Azure OpenAI | `aoai-arch-diagrams` | GPT-4o for text→JSON parsing |
| Storage Account | `starchdiagrams` | Persistent diagram storage |
| Log Analytics | `law-arch-diagrams` | Diagnostics |

### 1.2 Manual alternative (step by step)

```bash
# 1. Register providers
az provider register --namespace Microsoft.ContainerRegistry --wait
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az provider register --namespace Microsoft.CognitiveServices --wait
az provider register --namespace Microsoft.Storage --wait

# 2. Create resource group
az group create --name rg-arch-diagrams --location eastus

# 3. Create ACR and build image
az acr create --resource-group rg-arch-diagrams --name acrarchdiagrams --sku Basic --admin-enabled false
az acr build --registry acrarchdiagrams --image diagram-api:v1 diagram-api/

# 4. Create Container App environment
az containerapp env create --name diagram-env --resource-group rg-arch-diagrams --location eastus

# 5. Deploy Container App with system-assigned identity
az containerapp create \
  --name diagram-api \
  --resource-group rg-arch-diagrams \
  --environment diagram-env \
  --image mcr.microsoft.com/k8se/quickstart:latest \
  --target-port 8080 \
  --ingress external \
  --min-replicas 1 --max-replicas 3 \
  --cpu 1.0 --memory 2.0Gi \
  --system-assigned

# 6. Grant ACR pull and switch to real image
PRINCIPAL_ID=$(az containerapp identity show --name diagram-api --resource-group rg-arch-diagrams --query principalId -o tsv)
ACR_ID=$(az acr show --name acrarchdiagrams --resource-group rg-arch-diagrams --query id -o tsv)
az role assignment create --assignee $PRINCIPAL_ID --role "AcrPull" --scope $ACR_ID
az containerapp registry set --name diagram-api --resource-group rg-arch-diagrams --server acrarchdiagrams.azurecr.io --identity system
az containerapp update --name diagram-api --resource-group rg-arch-diagrams --image acrarchdiagrams.azurecr.io/diagram-api:v1

# 7. Create Azure OpenAI and deploy gpt-4o
az cognitiveservices account create --name aoai-arch-diagrams --resource-group rg-arch-diagrams --kind OpenAI --sku S0 --location eastus2 --custom-domain aoai-arch-diagrams
az cognitiveservices account deployment create --name aoai-arch-diagrams --resource-group rg-arch-diagrams --deployment-name gpt-4o --model-name gpt-4o --model-version "2024-11-20" --model-format OpenAI --sku-capacity 10 --sku-name "GlobalStandard"
AOAI_ID=$(az cognitiveservices account show --name aoai-arch-diagrams --resource-group rg-arch-diagrams --query id -o tsv)
az role assignment create --assignee $PRINCIPAL_ID --role "Cognitive Services OpenAI User" --scope $AOAI_ID

# 8. Create Storage Account
az storage account create --name starchdiagrams --resource-group rg-arch-diagrams --sku Standard_LRS --location eastus --https-only true --min-tls-version TLS1_2 --allow-blob-public-access false --allow-shared-key-access false
az storage container create --name diagrams --account-name starchdiagrams --auth-mode login
STORAGE_ID=$(az storage account show --name starchdiagrams --resource-group rg-arch-diagrams --query id -o tsv)
az role assignment create --assignee $PRINCIPAL_ID --role "Storage Blob Data Contributor" --scope $STORAGE_ID

# 9. Set environment variables
az containerapp update --name diagram-api --resource-group rg-arch-diagrams \
  --set-env-vars \
    "AZURE_OPENAI_ENDPOINT=https://aoai-arch-diagrams.openai.azure.com/" \
    "AZURE_OPENAI_DEPLOYMENT=gpt-4o" \
    "AZURE_STORAGE_ACCOUNT=starchdiagrams" \
    "AZURE_STORAGE_CONTAINER=diagrams"

# 10. Verify
curl https://<YOUR-CONTAINER-APP-FQDN>/health
# Expected: {"status": "ok"}
```

---

## Step 2: Create Azure AI Services Account (with Project Management)

This is the Foundry "Hub" equivalent. The AI Services account hosts models and the Foundry project.

### Via Azure CLI + REST API:

```bash
# Register the ML provider (one-time)
az provider register --namespace Microsoft.MachineLearningServices --wait
```

```bash
# Create the AI Services account
az cognitiveservices account create \
  --name ai-foundry-archdiag \
  --resource-group rg-arch-diagrams \
  --kind AIServices \
  --sku S0 \
  --location eastus \
  --custom-domain ai-foundry-archdiag
```

### Via Azure Portal:
1. Go to **portal.azure.com** → **Create a resource**
2. Search for **Azure AI services**
3. Fill in:
   - **Name**: `ai-foundry-archdiag`
   - **Resource group**: `rg-arch-diagrams`
   - **Region**: `East US`
   - **Pricing tier**: `S0`
4. Click **Review + Create** → **Create**

---

## Step 3: Enable Project Management on AI Services

This allows creating Foundry projects under the AI Services account.

```bash
# Create a file: enable-pm.json
cat > enable-pm.json << 'EOF'
{
  "kind": "AIServices",
  "location": "eastus",
  "sku": { "name": "S0" },
  "identity": { "type": "SystemAssigned" },
  "properties": {
    "customSubDomainName": "ai-foundry-archdiag",
    "allowProjectManagement": true,
    "publicNetworkAccess": "Enabled"
  }
}
EOF

# Apply via PUT (PATCH does not persist this setting reliably)
az rest --method PUT \
  --url "https://management.azure.com/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/rg-arch-diagrams/providers/Microsoft.CognitiveServices/accounts/ai-foundry-archdiag?api-version=2025-04-01-preview" \
  --body @enable-pm.json
```

### Via Azure Portal:
1. Go to **ai.azure.com** → Your AI Services resource
2. Under **Settings** → **Properties**, enable **Allow Project Management**

> **Important**: Use a full `PUT` (not `PATCH`) — the PATCH method does not reliably persist this setting.

### Verify:
```bash
az rest --method GET \
  --url "https://management.azure.com/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/rg-arch-diagrams/providers/Microsoft.CognitiveServices/accounts/ai-foundry-archdiag?api-version=2025-04-01-preview" \
  --query "properties.allowProjectManagement"
# Expected: true
```

---

## Step 4: Deploy gpt-4o Model

```bash
az cognitiveservices account deployment create \
  --name ai-foundry-archdiag \
  --resource-group rg-arch-diagrams \
  --deployment-name gpt-4o \
  --model-name gpt-4o \
  --model-version "2024-11-20" \
  --model-format OpenAI \
  --sku-capacity 10 \
  --sku-name "GlobalStandard"
```

### Via Azure Portal:
1. Go to **portal.azure.com** → **ai-foundry-archdiag** resource
2. Go to **Model deployments** → **+ Deploy model**
3. Select **gpt-4o**, version **2024-11-20**, **GlobalStandard**, capacity **10**
4. Click **Deploy**

---

## Step 5: Create Foundry Project Under AI Services

```bash
# Create a file: foundry-project.json
cat > foundry-project.json << 'EOF'
{
  "location": "eastus",
  "identity": { "type": "SystemAssigned" },
  "kind": "AIProject",
  "properties": {
    "friendlyName": "Architecture Diagram Agent",
    "displayName": "Architecture Diagram Agent"
  }
}
EOF

az rest --method PUT \
  --url "https://management.azure.com/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/rg-arch-diagrams/providers/Microsoft.CognitiveServices/accounts/ai-foundry-archdiag/projects/arch-diagram-agent?api-version=2025-04-01-preview" \
  --body @foundry-project.json
```

### Via Azure Portal:
1. Go to **ai.azure.com**
2. Click **+ Create project**
3. Select your AI Services resource (`ai-foundry-archdiag`)
4. Project name: `arch-diagram-agent`
5. Click **Create**

### Verify:
```bash
az rest --method GET \
  --url "https://management.azure.com/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/rg-arch-diagrams/providers/Microsoft.CognitiveServices/accounts/ai-foundry-archdiag/projects?api-version=2025-04-01-preview" \
  --query "value[].name"
# Expected: ["ai-foundry-archdiag/arch-diagram-agent"]
```

---

## Step 6: Grant RBAC Permissions

The Foundry project's managed identity needs access to the AI Services account.

```bash
# Get the project's principal ID (if created via REST, it has a system-assigned identity)
# Get the AI Services resource ID
AI_SVC_ID=$(az cognitiveservices account show --name ai-foundry-archdiag --resource-group rg-arch-diagrams --query id -o tsv)

# Your own user also needs these roles to run the agent creation script
USER_OBJECT_ID=$(az ad signed-in-user show --query id -o tsv)

# Grant yourself Cognitive Services OpenAI User (to create and test agents)
az role assignment create --assignee $USER_OBJECT_ID --role "Cognitive Services OpenAI User" --scope $AI_SVC_ID

# Grant yourself Cognitive Services Contributor (to manage deployments)
az role assignment create --assignee $USER_OBJECT_ID --role "Cognitive Services Contributor" --scope $AI_SVC_ID
```

### Via Azure Portal:
1. Go to **ai-foundry-archdiag** → **Access control (IAM)**
2. Click **+ Add role assignment**
3. Role: **Cognitive Services OpenAI User**
4. Assign to your user account
5. Repeat for **Cognitive Services Contributor**

---

## Step 7: Create the Foundry Agent with OpenAPI Tool

This is the key step — it replaces the entire Copilot Studio setup (Custom Connector + Topic + Nodes).

### 7.1 Run the automated script

```bash
cd foundry-agent/
python create_agent.py
```

Expected output:
```
Connecting to Azure AI Foundry...
Creating OpenAPI tool from spec...
Creating agent...

============================================================
  AGENT CREATED SUCCESSFULLY
============================================================
  Agent ID:    asst_Xfk1Pfb64KeNY5whds6XP893
  Agent Name:  Azure Architecture Diagram Generator
  Model:       gpt-4o
  Tools:       1 tool(s) configured
============================================================
```

**Save the Agent ID** — you'll need it for testing and production.

### 7.2 What the script does (manual equivalent)

The script uses the `azure-ai-agents` Python SDK to:

1. **Connect** to the Foundry project endpoint:
   ```
   https://ai-foundry-archdiag.services.ai.azure.com/api/projects/arch-diagram-agent
   ```

2. **Load the OpenAPI spec** (`openapi-spec-v3.json`) which defines the `/chat` endpoint

3. **Create an OpenAPI tool** with anonymous auth (the Container App has no auth):
   ```python
   from azure.ai.agents.models import OpenApiTool, OpenApiAnonymousAuthDetails

   openapi_tool = OpenApiTool(
       name="DiagramAPI",
       description="Generates Azure architecture diagrams...",
       spec=openapi_spec,        # The loaded JSON spec
       auth=OpenApiAnonymousAuthDetails(),
   )
   ```

4. **Create the agent** with the system prompt and tool:
   ```python
   agent = client.create_agent(
       model="gpt-4o",
       name="Azure Architecture Diagram Generator",
       instructions=INSTRUCTIONS,  # The full system prompt
       tools=openapi_tool.definitions,
   )
   ```

### 7.3 Via Azure AI Foundry Portal (manual)

1. Go to **ai.azure.com** → open project **arch-diagram-agent**
2. Navigate to **Build** → **Agents**
3. Click **+ New agent**
4. **Name**: `Azure Architecture Diagram Generator`
5. **Model**: Select `gpt-4o` from `ai-foundry-archdiag`
6. **Instructions**: Paste the contents of `foundry_agent_instructions.md`
7. Under **Tools** → **+ Add tool** → **OpenAPI**
8. Upload `openapi-spec-v3.json`
9. Authentication: **None** (anonymous)
10. Select only the **Chat** operation
11. Click **Save**

---

## Step 8: Test the Agent

### 8.1 Automated test script

```bash
# Update AGENT_ID in test_agent.py with your agent ID, then:
python test_agent.py
```

Expected output:
```
Agent: Azure Architecture Diagram Generator (asst_Xfk1Pfb64KeNY5whds6XP893)
Model: gpt-4o
Tools: 1

============================================================
  TEST 1: Diagram Generation
============================================================
Thread: thread_xxx
Message sent: msg_xxx
Run started: run_xxx (status: RunStatus.QUEUED)
  Status: RunStatus.IN_PROGRESS
  Status: RunStatus.COMPLETED

Run completed: RunStatus.COMPLETED

--- Conversation ---

[USER]:
I need a 3-tier web app with a load balancer, 2 web VMs, Redis cache, and a SQL database

[ASSISTANT]:
Your architecture diagram has been generated!
...components listed...download links...
```

### 8.2 Test via Azure AI Foundry Playground (manual)

1. Go to **ai.azure.com** → project → **Agents**
2. Select your agent → Click **Test** (right panel)
3. Try these prompts:

   **Test 1 — Diagram creation:**
   ```
   I need a 3-tier web app with a load balancer, 2 web VMs, Redis cache, and a SQL database
   ```

   **Test 2 — Help:**
   ```
   What can you do?
   ```

   **Test 3 — Complex architecture:**
   ```
   Hub-spoke network with a firewall in the hub, two spokes each with an app service and SQL database, Key Vault in the hub
   ```

   **Test 4 — Modification:**
   ```
   Add a Redis cache between the web servers and the database
   ```

   **Test 5 — IaC input:**
   ```
   Here's my Terraform: resource "azurerm_virtual_network" "main" {}
   resource "azurerm_linux_virtual_machine" "web" { count = 2 }
   ```

### 8.3 Test via API (Python)

```python
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import MessageRole

ENDPOINT = "https://ai-foundry-archdiag.services.ai.azure.com/api/projects/arch-diagram-agent"
AGENT_ID = "asst_Xfk1Pfb64KeNY5whds6XP893"  # Replace with your agent ID

client = AgentsClient(endpoint=ENDPOINT, credential=DefaultAzureCredential())
thread = client.threads.create()

client.messages.create(
    thread_id=thread.id,
    role=MessageRole.USER,
    content="A web app with a load balancer and 2 VMs",
)

run = client.runs.create_and_process(thread_id=thread.id, agent_id=AGENT_ID)
messages = client.messages.list(thread_id=thread.id)
for msg in messages:
    for c in msg.content:
        if hasattr(c, "text"):
            print(c.text.value)
```

---

## Step 9: Deploy to Production

### 9.1 Container App Production Hardening

```bash
# Set minimum replicas to avoid cold starts
az containerapp update --name diagram-api --resource-group rg-arch-diagrams --min-replicas 1

# Enable Azure AD authentication on the Container App (optional)
az containerapp auth update --name diagram-api --resource-group rg-arch-diagrams \
  --unauthenticated-client-action RedirectToLoginPage \
  --set platform.enabled=true

# Enable HTTPS-only
az containerapp ingress update --name diagram-api --resource-group rg-arch-diagrams --transport https
```

### 9.2 Agent API Endpoint for Integration

After creating the agent, your applications can interact with it via:

**Endpoint**: `https://ai-foundry-archdiag.services.ai.azure.com/api/projects/arch-diagram-agent`

**Authentication**: Azure AD Bearer token (scope: `https://cognitiveservices.azure.com/.default`)

### 9.3 Deploy as a Web Application

```python
# Flask/FastAPI wrapper for the Foundry Agent
from flask import Flask, request, jsonify
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import MessageRole

app = Flask(__name__)
ENDPOINT = "https://ai-foundry-archdiag.services.ai.azure.com/api/projects/arch-diagram-agent"
AGENT_ID = "asst_Xfk1Pfb64KeNY5whds6XP893"

credential = DefaultAzureCredential()
client = AgentsClient(endpoint=ENDPOINT, credential=credential)

@app.route("/api/chat", methods=["POST"])
def chat():
    user_message = request.json.get("message", "")
    thread = client.threads.create()
    client.messages.create(thread_id=thread.id, role=MessageRole.USER, content=user_message)
    run = client.runs.create_and_process(thread_id=thread.id, agent_id=AGENT_ID)

    messages = client.messages.list(thread_id=thread.id)
    response = ""
    for msg in messages:
        if msg.role == "assistant":
            for c in msg.content:
                if hasattr(c, "text"):
                    response = c.text.value
    return jsonify({"reply": response})
```

### 9.4 Deploy to Microsoft Teams

1. In **ai.azure.com** → Agents → Select your agent
2. Click **Deploy** → **Microsoft Teams**
3. Follow the Teams app registration flow
4. Users can chat with the agent directly in Teams

### 9.5 Production Monitoring

```bash
# Container App logs
az containerapp logs show --name diagram-api --resource-group rg-arch-diagrams --follow

# Agent usage metrics — view in Azure Portal
# Go to ai-foundry-archdiag → Metrics → Agent runs, tokens used, etc.
```

---

## Step 10: Ongoing Operations

### Rebuild and Redeploy the Backend

```bash
# After code changes to diagram-api/
az acr build --registry acrarchdiagrams --image diagram-api:v2 diagram-api/ --no-logs
az containerapp update --name diagram-api --resource-group rg-arch-diagrams --image acrarchdiagrams.azurecr.io/diagram-api:v2
```

### Update Agent Instructions

```python
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient

client = AgentsClient(
    endpoint="https://ai-foundry-archdiag.services.ai.azure.com/api/projects/arch-diagram-agent",
    credential=DefaultAzureCredential(),
)

client.update_agent(
    agent_id="asst_Xfk1Pfb64KeNY5whds6XP893",
    instructions="<new instructions here>",
)
```

### Delete and Recreate Agent

```python
client.delete_agent(agent_id="asst_Xfk1Pfb64KeNY5whds6XP893")
# Then run create_agent.py again
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `The project does not exist` | Ensure `allowProjectManagement=true` on the AI Services account (use PUT, not PATCH) |
| Agent doesn't call the tool | Check that OpenAPI spec is valid and instructions mention "Call the Chat function" |
| Tool returns 404 | Container App may have scaled to zero. Set `--min-replicas 1` |
| Tool returns 503 | Azure OpenAI env vars not set on Container App |
| Tool timeout | Cold start — wait and retry; or set `--min-replicas 1` |
| Download links expired | Blob SAS URLs valid 24h. Regenerate the diagram. |
| `allowProjectManagement` won't persist | Must use full `PUT` request, not `PATCH` |
| RBAC errors | Ensure your user has `Cognitive Services OpenAI User` + `Cognitive Services Contributor` on the AI Services account |

---

## Resources Created Summary

| Resource | Name | Type | Region | Purpose |
|----------|------|------|--------|---------|
| Resource Group | `rg-arch-diagrams` | Resource Group | East US | All resources |
| Container Registry | `acrarchdiagrams` | ACR Basic | East US | Docker images |
| Container App Env | `diagram-env` | Container App Env | East US | App hosting |
| Container App | `diagram-api` | Container App | East US | FastAPI backend |
| Azure OpenAI | `aoai-arch-diagrams` | OpenAI S0 | East US 2 | Backend text→JSON |
| Storage Account | `starchdiagrams` | Storage V2 | East US | Diagram file persistence |
| AI Services | `ai-foundry-archdiag` | AIServices S0 | East US | Foundry hub + gpt-4o |
| Foundry Project | `arch-diagram-agent` | AI Project | East US | Agent hosting |
| Log Analytics | `law-arch-diagrams` | LA Workspace | East US | Diagnostics |

### Security Configuration
- ✅ Managed Identity for all service-to-service auth (no stored secrets)
- ✅ ACR admin credentials disabled — Container App pulls via MI
- ✅ Storage: HTTPS-only, TLS 1.2, shared-key disabled, no public blob access
- ✅ Blob SAS via user delegation keys (24h expiry)
- ✅ Container runs as non-root user (`appuser`)
- ✅ HTTPS-only ingress
- ✅ Azure AD authentication for Foundry Agent API
