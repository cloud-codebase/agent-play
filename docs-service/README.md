# Documentation Service (`docs-service`)

Stateless FastMCP server on Cloud Run exposing documentation search tools (`query_product_docs` for public docs and `query_customer_docs` for ACL-enforced customer docs) backed by Vertex AI Search.

## Prerequisites

Provision the infrastructure in `../infra` first:

```bash
terraform -chdir=../infra init -backend-config=backend.tfbackend
terraform -chdir=../infra apply
```

## Deployment

Submit the Cloud Build pipeline from this directory. It builds and pushes the container image, deploys `docs-service` to Cloud Run, generates `toolspec.json` from FastMCP, and updates the service definition in Agent Registry:

```bash
PROJECT_ID="your-project-id"
REGION="europe-west4"

gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --config="cloudbuild.yaml" \
  --service-account="projects/${PROJECT_ID}/serviceAccounts/cloudbuild@${PROJECT_ID}.iam.gserviceaccount.com" \
  --substitutions="\
_ARTIFACT_REPO_URL=${REGION}-docker.pkg.dev/${PROJECT_ID}/containers,\
_PYTHON_REPO_URL=https://${REGION}-python.pkg.dev/${PROJECT_ID}/python/,\
_REGION=${REGION},\
_PROJECT_ID=${PROJECT_ID}" \
  .
```
