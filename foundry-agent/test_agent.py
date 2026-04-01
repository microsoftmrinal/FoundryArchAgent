"""
Test the Azure Architecture Diagram Generator agent in Azure AI Foundry.
Creates a thread, sends a message, runs the agent, and displays results.
"""
import time
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import ListSortOrder, MessageRole

ENDPOINT = "https://ai-foundry-archdiag.services.ai.azure.com/api/projects/arch-diagram-agent"
AGENT_ID = "asst_Xfk1Pfb64KeNY5whds6XP893"

credential = DefaultAzureCredential()
client = AgentsClient(endpoint=ENDPOINT, credential=credential)

# Verify agent exists
agent = client.get_agent(agent_id=AGENT_ID)
print(f"Agent: {agent.name} ({agent.id})")
print(f"Model: {agent.model}")
print(f"Tools: {len(agent.tools)}")
print()

# Create a thread and send a test message
print("=" * 60)
print("  TEST 1: Diagram Generation")
print("=" * 60)
thread = client.threads.create()
print(f"Thread: {thread.id}")

message = client.messages.create(
    thread_id=thread.id,
    role=MessageRole.USER,
    content="I need a 3-tier web app with a load balancer, 2 web VMs, Redis cache, and a SQL database",
)
print(f"Message sent: {message.id}")

# Run the agent
run = client.runs.create(thread_id=thread.id, agent_id=AGENT_ID)
print(f"Run started: {run.id} (status: {run.status})")

# Poll for completion
while run.status in ("queued", "in_progress", "requires_action"):
    time.sleep(2)
    run = client.runs.get(thread_id=thread.id, run_id=run.id)
    print(f"  Status: {run.status}")

print(f"\nRun completed: {run.status}")

if run.status == "failed":
    print(f"Error: {run.last_error}")
else:
    # Get messages
    messages = client.messages.list(thread_id=thread.id, order=ListSortOrder.ASCENDING)
    print("\n--- Conversation ---")
    for msg in messages:
        role = msg.role.upper()
        for content in msg.content:
            if hasattr(content, "text"):
                print(f"\n[{role}]:")
                print(content.text.value[:2000])  # Truncate for readability
    print("\n--- End ---")

print(f"\n{'=' * 60}")
print("  TEST COMPLETE")
print(f"{'=' * 60}")
