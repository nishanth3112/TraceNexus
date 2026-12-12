# Deploying Trace Nexus

The API runs as one container on **Amazon ECS Express Mode** (us-east-1), the database is
**Supabase** Postgres, and the web app is on **Cloudflare Pages**. Deploys are run by hand from a
laptop; CI holds no secrets.

| Piece | What it is | Cost while running |
|---|---|---|
| ECS Express Mode service | 1 Fargate task (1 vCPU, 2 GB) behind a load balancer with HTTPS | ~$36/month + ~$16–20/month for the load balancer |
| Secrets Manager | one secret holding seven values | ~$0.40/month |
| ECR, CloudWatch Logs | the image and 14 days of logs | cents |
| Supabase | free plan, East US (North Virginia) | $0 |
| Cloudflare Pages | free plan | $0 |

The service runs **exactly one task**. Investigation runs and the ingestion loop live inside the
API process, and a task marks any run it didn't start as `interrupted` when it boots. So a deploy
interrupts runs in flight; start investigations after a deploy, not during one.

Needs: AWS CLI v2 signed in to the team account, Docker running, Node.js LTS, and `uv`.

## 1. Supabase (once)

1. Create a project at <https://supabase.com/dashboard>: region **East US (North Virginia)**, a
   strong database password (keep it in your password manager).
2. **Connect → Session pooler** gives a URI like
   `postgresql://postgres.<ref>:<password>@aws-0-us-east-1.pooler.supabase.com:5432/postgres`.
   Use the session pooler, not the direct connection: the direct host is IPv6-only, and the ECS
   task reaches the internet over IPv4.
3. For SQLAlchemy, change the scheme to `postgresql+psycopg://`. That string is `DATABASE_URL`.

The migrations create the `vector` extension themselves; nothing else to set up.

## 2. Pick the web app's name (once)

The web app's URL is `https://<project>.pages.dev`. Choose the project name now (we use
`trace-nexus`; if it's taken, pick another and use it everywhere below), because the API's CORS
setting needs the URL:

```bash
export CORS_ORIGINS=https://trace-nexus.pages.dev
```

## 3. AWS (once)

```bash
export AWS_REGION=us-east-1
aws ecr create-repository --repository-name trace-nexus-api
aws logs create-log-group --log-group-name /ecs/trace-nexus-api
aws logs put-retention-policy --log-group-name /ecs/trace-nexus-api --retention-in-days 14
```

**The secret.** Write the seven values into a file **outside the repo**, create the secret, then
delete the file. Generate `APP_SECRET` with
`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`; the demo passwords are yours to
choose.

```bash
cat > ~/trace-nexus-secret.json <<'EOF'
{
  "DATABASE_URL": "postgresql+psycopg://postgres.<ref>:<password>@aws-0-us-east-1.pooler.supabase.com:5432/postgres",
  "GEMINI_API_KEY": "...",
  "OPENROUTER_API_KEY": "...",
  "ETHERSCAN_API_KEY": "...",
  "APP_SECRET": "...",
  "DEMO_ANALYST_PASSWORD": "...",
  "DEMO_VIEWER_PASSWORD": "..."
}
EOF
export SECRET_ARN=$(aws secretsmanager create-secret --name trace-nexus/api \
  --secret-string file://$HOME/trace-nexus-secret.json --query ARN --output text)
rm ~/trace-nexus-secret.json
```

**The two roles.** The execution role pulls the image, writes logs and reads that one secret. The
infrastructure role lets ECS create the load balancer, security groups and scaling for the
service.

```bash
aws iam create-role --role-name trace-nexus-execution --assume-role-policy-document \
  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
aws iam attach-role-policy --role-name trace-nexus-execution \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
aws iam put-role-policy --role-name trace-nexus-execution --policy-name read-api-secret \
  --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"secretsmanager:GetSecretValue\",\"Resource\":\"$SECRET_ARN\"}]}"

aws iam create-role --role-name trace-nexus-infrastructure --assume-role-policy-document \
  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
aws iam attach-role-policy --role-name trace-nexus-infrastructure \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices

export EXECUTION_ROLE_ARN=$(aws iam get-role --role-name trace-nexus-execution --query Role.Arn --output text)
export INFRASTRUCTURE_ROLE_ARN=$(aws iam get-role --role-name trace-nexus-infrastructure --query Role.Arn --output text)
```

## 4. Deploy the API

From the repo root, with `SECRET_ARN` and `CORS_ORIGINS` exported:

```bash
scripts/deploy_api.sh create    # first time; needs the two role ARNs too
scripts/deploy_api.sh update    # every later deploy
```

The script builds the image for `linux/amd64`, pushes it to ECR tagged with the commit, and sends
the full container config: `LLM_MODE=live`, live ingestion, `CORS_ORIGINS`, and the seven secrets
read from Secrets Manager. The service's HTTPS URL is in the create command's output and on the
service's page in the ECS console. On every start the container migrates the database, embeds any
changed knowledge-base files, then serves on port 8000; the load balancer checks `/health`.

Logs: `aws logs tail /ecs/trace-nexus-api --follow`.

## 5. Deploy the web app

Use the API's URL from step 4. Shell variables override the repo's `.env` during the build.

```bash
cd apps/web
npm ci
VITE_API_BASE_URL=https://<api-url> VITE_USE_MOCKS=false npm run build
npx wrangler pages project create trace-nexus --production-branch main   # once
npx wrangler pages deploy dist --project-name trace-nexus
```

## 6. Smoke test

```bash
uv run python apps/api/scripts/smoke.py https://<api-url> --origin "$CORS_ORIGINS"
uv run python apps/api/scripts/smoke.py https://<api-url> --investigate   # real model calls, a few cents
```

It asks for the analyst password (or reads `SMOKE_PASSWORD`). Then sign in on the web app as
`analyst` and open an alert.

## Changing a secret

Update the value, then redeploy so the task reads it:

```bash
aws secretsmanager put-secret-value --secret-id trace-nexus/api --secret-string file://$HOME/trace-nexus-secret.json
scripts/deploy_api.sh update
```

## Tearing it down

The ECS service and its load balancer are the only real costs; delete them when the demo is over.

```bash
aws ecs delete-express-gateway-service --service-arn arn:aws:ecs:us-east-1:<account>:service/default/trace-nexus-api
aws ecr delete-repository --repository-name trace-nexus-api --force
aws secretsmanager delete-secret --secret-id trace-nexus/api
aws logs delete-log-group --log-group-name /ecs/trace-nexus-api
```

Then pause or delete the Supabase project, and delete the Pages project in the Cloudflare
dashboard.
