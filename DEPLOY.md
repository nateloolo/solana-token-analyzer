# Deploying to AWS

This deploys the FastAPI web service as a container on **AWS ECS Fargate** behind
an **Application Load Balancer**, with all infrastructure defined in **Terraform**
and a **GitHub Actions** pipeline that ships every push to `main`.

```
GitHub push ──▶ Actions ──▶ build image ──▶ ECR ──▶ ECS Fargate ──▶ ALB ──▶ you
                                   ▲
                              Terraform provisions ECR, ECS, ALB, IAM, logs
```

> **Cost:** roughly **$25/month** if left running 24/7 — ALB ~$16, one 0.25‑vCPU
> Fargate task ~$9, ECR/logs a few cents. Not free-tier. `terraform destroy`
> (step 7) takes it back to $0. A cheaper serverless variant is noted at the end.

---

## 0. One-time: tools

Install locally (macOS with Homebrew):

```bash
brew install awscli terraform
# Docker Desktop must be running for the first manual image push.
docker --version
```

## 1. Create an AWS account

1. Sign up at <https://aws.amazon.com> (needs a card; there is a free tier but
   this stack costs a little — see the cost note above).
2. In the console, go to **Billing → Budgets** and create a **$10/month zero-spend
   or cost budget** with an email alert. Do this before anything else.
3. Create an admin user for yourself instead of using the root account:
   **IAM → Users → Create user** → attach `AdministratorAccess` →
   **Security credentials → Create access key → CLI**.

```bash
aws configure          # paste the access key, secret, region (us-east-1), json
aws sts get-caller-identity   # should print your account id
```

## 2. Configure Terraform variables

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars: set github_repo, optionally birdeye_api_key
```

## 3. Provision the infrastructure

```bash
terraform init
terraform apply         # review the plan, type "yes"
```

This creates the ECR repo, ECS cluster/service, ALB, IAM roles, the GitHub OIDC
provider, and the CI deploy role. The ECS service will start but stay unhealthy
until the first image exists — that's the next step.

Save the outputs:

```bash
terraform output
```

You'll use `ecr_repository_url`, `alb_url`, and `github_actions_role_arn`.

## 4. Push the first image manually

The CI pipeline handles every later deploy, but the service needs one image to
start:

```bash
cd ..                                   # repo root
AWS_REGION=$(terraform -chdir=terraform output -raw aws_region)
ECR_URL=$(terraform -chdir=terraform output -raw ecr_repository_url)

aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "${ECR_URL%/*}"

# --platform linux/amd64 matters on Apple Silicon: Fargate runs x86_64 here,
# so a native arm64 image would fail to start. (GitHub's CI runner is x86,
# so the pipeline doesn't need this flag.)
docker build --platform linux/amd64 -t "$ECR_URL:latest" .
docker push "$ECR_URL:latest"

# force the service to pull it
aws ecs update-service \
  --cluster solana-token-analyzer \
  --service solana-token-analyzer \
  --force-new-deployment --region "$AWS_REGION"
```

Wait ~2 minutes, then:

```bash
curl -s "$(terraform -chdir=terraform output -raw alb_url)/healthz"   # {"status":"ok"}
open "$(terraform -chdir=terraform output -raw alb_url)"              # the dashboard
```

## 5. Wire up CI/CD

In the GitHub repo → **Settings → Secrets and variables → Actions**:

| Kind     | Name           | Value                                             |
|----------|----------------|--------------------------------------------------|
| Secret   | `AWS_ROLE_ARN` | `terraform output -raw github_actions_role_arn`   |
| Variable | `AWS_REGION`   | your region, only if not `us-east-1`              |

Now every push to `main` that touches `app/`, `Dockerfile`, or `requirements.txt`
builds a new image and rolls it out. Trigger it once from the **Actions** tab
(`deploy` → *Run workflow*) to confirm.

## 6. (Optional) HTTPS with a custom domain

1. Buy/route a domain (Route 53 or elsewhere).
2. `aws acm request-certificate --domain-name analyzer.example.com --validation-method DNS`
   and add the CNAME it gives you.
3. Uncomment the `aws_lb_listener "https"` block in `terraform/alb.tf`, add an
   `aws_acm_certificate` data source, point `:80` at a redirect to `:443`,
   `terraform apply`.
4. Add a Route 53 alias record from your domain to the ALB.

## 7. Tear down

```bash
cd terraform
terraform destroy
```

Removes everything and stops all charges. `force_delete` is set on the ECR repo
so images don't block it.

---

## Cheaper alternative: serverless

If ~$25/mo is too much for an always-on portfolio piece, the same container runs
on **AWS App Runner** (scales to a low floor, ~$5/mo) or as **Lambda + API
Gateway** via an ASGI adapter (`mangum`), which is effectively $0 at portfolio
traffic. Ask and this repo can ship a `terraform/` variant for either — the app
code doesn't change.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| ALB returns 503 | Task not healthy yet. `aws ecs describe-services --cluster solana-token-analyzer --services solana-token-analyzer` → `events`. Logs: CloudWatch `/ecs/solana-token-analyzer`. |
| Task keeps restarting | Usually a bad image or crash on boot. `aws logs tail /ecs/solana-token-analyzer --follow`. |
| CI: `Not authorized to perform sts:AssumeRoleWithWebIdentity` | `github_repo` in `terraform.tfvars` doesn't match `owner/name`, or `AWS_ROLE_ARN` secret is wrong. |
| CI: ECR push denied | Re-run `terraform apply`; the deploy role policy may not have applied. |
| `terraform apply` fails on default VPC | Some newer accounts have no default VPC. Create one: `aws ec2 create-default-vpc`. |
| `EntityAlreadyExists: ...oidc-provider/token.actions.githubusercontent.com` | The account already has the GitHub OIDC provider. Import it: `terraform import aws_iam_openid_connect_provider.github arn:aws:iam::<ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com` then re-apply. |
| Task starts then dies with `exec format error` | An arm64 image on x86_64 Fargate. Rebuild with `--platform linux/amd64` (step 4). |
