# Azure Architecture Diagram Agent — Azure AI Foundry Edition

An AI agent that generates editable Azure architecture diagrams (PNG + draw.io) from plain text descriptions. Built on **Azure AI Foundry** with a FastAPI backend on Azure Container Apps.

## What It Does

Describe your architecture in plain English → Get a professional diagram with download links.

```
User: "I need a 3-tier web app with a load balancer, 2 VMs, Redis cache, and SQL database"

Agent: Generates diagram with all components, connections, and groups.
       Returns PNG + editable .drawio file with download links.
```

## Architecture

```
Azure AI Foundry Agent  →  POST /chat  →  Container App (FastAPI)
     (gpt-4o)                                    │
                                          Azure OpenAI (text→JSON)
                                                  │
                                          diagrams library → PNG/draw.io
                                                  │
                                          Blob Storage (persistent URLs)
```

## Quick Start

### Prerequisites
- Azure subscription with Contributor access
- Azure CLI (`az`) ≥ 2.60
- Python 3.10+

### 1. Deploy the Backend
```powershell
.\deploy.ps1
```

### 2. Set Up Foundry Agent
```bash
pip install azure-ai-projects azure-ai-agents azure-identity
cd foundry-agent
python create_agent.py
```

### 3. Test
```bash
python test_agent.py
```

## Project Structure

```
├── README.md
├── FOUNDRY_STEP_BY_STEP_GUIDE.md       # Complete deployment walkthrough
├── deploy.ps1                           # Backend infrastructure deployment
├── foundry-agent/                       # Foundry Agent scripts
│   ├── create_agent.py                  # Creates the agent with OpenAPI tool
│   ├── test_agent.py                    # End-to-end test script
│   ├── foundry_agent_instructions.md    # Agent system prompt
│   └── openapi-spec-v3.json            # OpenAPI 3.0 spec for the /chat tool
├── diagram-api/                         # FastAPI backend (Container App)
│   ├── Dockerfile                       # Multi-stage, non-root container
│   ├── openapi-spec.json               # Swagger 2.0 spec (backward compat)
│   └── app/
│       ├── main.py                      # FastAPI app (/chat, /generate, /health)
│       ├── diagram_builder.py           # Diagram generation engine
│       ├── icon_mappings.py             # 60+ Azure component mappings
│       └── requirements.txt             # Python dependencies
├── knowledge/                           # Agent knowledge sources
│   ├── architecture_patterns.md         # 7 common Azure patterns
│   └── component_reference.md           # Component types, tiers, ports
└── infra/                               # ARM/REST API body files
    ├── ai-svc-put.json                  # AI Services account definition
    └── foundry-project.json             # Foundry project definition
```

## Supported Azure Services (60+ aliases)

VMs, Load Balancers, Application Gateway, Front Door, SQL Server, Cosmos DB, Redis Cache, Storage Accounts, Function Apps, Container Instances, App Services, Key Vault, VNets, NSGs, Firewalls, Service Bus, Private Endpoints, Managed Identity, Log Analytics, App Insights, and more.

## Documentation

- **[FOUNDRY_STEP_BY_STEP_GUIDE.md](FOUNDRY_STEP_BY_STEP_GUIDE.md)** — Complete step-by-step deployment, testing, and production guide

## License

MIT
