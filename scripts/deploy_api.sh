#!/usr/bin/env bash
# Build and push the API image, then create or update the ECS Express Mode service.
# Run from the repo root (see docs/deploy.md):
#   scripts/deploy_api.sh create   # once
#   scripts/deploy_api.sh update   # every redeploy
# Both send the full container config, so an update never drops a secret or setting.
set -euo pipefail

ACTION=${1:?usage: scripts/deploy_api.sh create|update}
# The image is tagged with the commit, so everything that goes into it must be committed:
# otherwise uncommitted or untracked files ship under a tag that doesn't contain them.
IMAGE_PATHS=(Dockerfile .dockerignore pyproject.toml uv.lock .python-version apps/api data/knowledge
  evals/results/latest.json)
if [ -n "$(git status --porcelain -- "${IMAGE_PATHS[@]}")" ]; then
  echo "Commit or stash these first; they would ship as $(git rev-parse --short HEAD):" >&2
  git status --short -- "${IMAGE_PATHS[@]}" >&2
  exit 1
fi
: "${SECRET_ARN:?set SECRET_ARN to the trace-nexus/api secret ARN}"
: "${CORS_ORIGINS:?set CORS_ORIGINS to the web app URL}"
REGION=${AWS_REGION:-us-east-1}
SERVICE=trace-nexus-api
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"
IMAGE="$REGISTRY/$SERVICE:$(git rev-parse --short HEAD)"

aws ecr get-login-password --region "$REGION" |
  docker login --username AWS --password-stdin "$REGISTRY"
docker build --platform linux/amd64 -t "$IMAGE" .
docker push "$IMAGE"

# Each secret is one key of the JSON secret: <arn>:<key>::
secrets=""
for key in DATABASE_URL GEMINI_API_KEY OPENROUTER_API_KEY ETHERSCAN_API_KEY APP_SECRET \
  DEMO_ANALYST_PASSWORD DEMO_VIEWER_PASSWORD; do
  secrets+="${secrets:+,}{\"name\":\"$key\",\"valueFrom\":\"$SECRET_ARN:$key::\"}"
done
CONTAINER=$(cat <<JSON
{
  "image": "$IMAGE",
  "containerPort": 8000,
  "awsLogsConfiguration": {"logGroup": "/ecs/$SERVICE", "logStreamPrefix": "ecs"},
  "environment": [
    {"name": "LLM_MODE", "value": "live"},
    {"name": "INGESTION_ENABLED", "value": "true"},
    {"name": "INGESTION_MODE", "value": "live"},
    {"name": "CORS_ORIGINS", "value": "$CORS_ORIGINS"}
  ],
  "secrets": [$secrets]
}
JSON
)

if [ "$ACTION" = create ]; then
  : "${EXECUTION_ROLE_ARN:?}" "${INFRASTRUCTURE_ROLE_ARN:?}"
  # Exactly one task: investigation runs and the ingestion loop live inside the API process.
  aws ecs create-express-gateway-service --region "$REGION" --service-name "$SERVICE" \
    --execution-role-arn "$EXECUTION_ROLE_ARN" \
    --infrastructure-role-arn "$INFRASTRUCTURE_ROLE_ARN" \
    --health-check-path /health --cpu 1024 --memory 2048 \
    --scaling-target minTaskCount=1,maxTaskCount=1 \
    --primary-container "$CONTAINER"
else
  aws ecs update-express-gateway-service --region "$REGION" \
    --service-arn "arn:aws:ecs:$REGION:$ACCOUNT:service/default/$SERVICE" \
    --primary-container "$CONTAINER"
fi
