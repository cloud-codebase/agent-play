# Documentation Agent (`docs-agent`)

ADK specialist agent on Vertex AI Agent Engine that answers product and customer documentation questions using allowlisted MCP servers discovered from Agent Registry (`docs-service`), and exposes an A2A v1.0/v0.3 HTTP+JSON interface for `orchestrator-agent`.

## Prerequisites

1. Provision the infrastructure in `../infra`:

   ```bash
   terraform -chdir=../infra init -backend-config=backend.tfbackend
   terraform -chdir=../infra apply
   ```

2. Add the OAuth 2.0 callback URL (`terraform -chdir=../infra output -raw google_3lo_oauth_redirect_url`) to your Google OAuth 2.0 Web Client's **Authorized redirect URIs** in Google Cloud Console (**APIs & Services > Credentials**).

## Deployment

Submit the Cloud Build pipeline from this directory. It builds and pushes the container image, updates the Reasoning Engine with the A2A agent card and `a2a_extension` class methods, and Vertex AI auto-registers `docs-agent` as an A2A agent in Agent Registry:

```bash
PROJECT_ID="your-project-id"
REGION="europe-west4"
AGENT_ENGINE_ID=$(terraform -chdir=../infra output -raw docs_agent_reasoning_engine_id)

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
