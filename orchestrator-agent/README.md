# Orchestrator Agent (`orchestrator-agent`)

ADK orchestrator agent on Vertex AI Agent Engine that dynamically discovers allowlisted A2A specialist agents from Agent Registry (`docs-agent`), delegates domain queries via A2A (`AgentTool`), and enforces strict fail-closed grounding.

## Prerequisites

1. Provision the infrastructure in `../infra`:

   ```bash
   terraform -chdir=../infra init -backend-config=backend.tfbackend
   terraform -chdir=../infra apply
   ```

2. Deploy [`docs-agent`](../docs-agent/README.md) so its A2A endpoint and agent card are registered in Agent Registry.
3. Add the OAuth 2.0 callback URL (`terraform -chdir=../infra output -raw google_3lo_oauth_redirect_url`) to your Google OAuth 2.0 Web Client's **Authorized redirect URIs** in Google Cloud Console (**APIs & Services > Credentials**).

## Deployment

Submit the Cloud Build pipeline from this directory. It builds and pushes the container image and updates the Reasoning Engine:

```bash
PROJECT_ID="your-project-id"
REGION="europe-west4"
AGENT_ENGINE_ID=$(terraform -chdir=../infra output -raw orchestrator_agent_reasoning_engine_id)

gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --config="cloudbuild.yaml" \
  --service-account="projects/${PROJECT_ID}/serviceAccounts/cloudbuild@${PROJECT_ID}.iam.gserviceaccount.com" \
  --substitutions="\
_ARTIFACT_REPO_URL=${REGION}-docker.pkg.dev/${PROJECT_ID}/containers,\
_PYTHON_REPO_URL=https://${REGION}-python.pkg.dev/${PROJECT_ID}/python/,\
_AGENT_ENGINE_ID=${AGENT_ENGINE_ID}" \
  .
```

## Register in Gemini Enterprise

Register the deployed Reasoning Engine in the Gemini Enterprise `default_assistant` (either via **Gemini Enterprise > Apps > gemini-enterprise > Agents > Add Custom Agent via Agent Runtime** in Cloud Console with a 3LO `Authorization`, or via REST API):

```bash
PROJECT_ID="your-project-id"
AGENT_ENGINE_ID=$(terraform -chdir=../infra output -raw orchestrator_agent_reasoning_engine_id)
GE_ENGINE_ID=$(terraform -chdir=../infra output -raw gemini_enterprise_engine_id)

curl -X POST \
  "https://eu-discoveryengine.googleapis.com/v1alpha/projects/${PROJECT_ID}/locations/eu/collections/default_collection/engines/${GE_ENGINE_ID}/assistants/default_assistant/agents" \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "Content-Type: application/json" \
  -H "x-goog-user-project: ${PROJECT_ID}" \
  -d "{
    \"displayName\": \"Orchestrator Agent\",
    \"description\": \"General assistant that delegates documentation and specialist tasks to discovered A2A agents.\",
    \"adkAgentDefinition\": {
      \"provisionedReasoningEngine\": {
        \"reasoningEngine\": \"${AGENT_ENGINE_ID}\"
      }
    }
  }"
```
