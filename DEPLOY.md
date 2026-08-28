# Deploying to AWS (serverless, ~$0)

The web service runs as an **AWS Lambda container image** exposed through a
**Lambda Function URL**. Infrastructure is **Terraform**; every push to `main`
ships via **GitHub Actions**.

```
GitHub push ─▶ Actions ─▶ build image ─▶ ECR ─▶ aws lambda update-function-code
                                 ▲
                    Terraform provisions ECR, Lambda, Function URL, IAM, logs

browser ─▶ Lambda Function URL (HTTPS) ─▶ Lambda ─▶ dashboard
```

> **Cost:** effectively **$0**. Lambda's free tier — 1M requests + 400,000
> GB-seconds **per month, with no 12-month expiry** — covers a portfolio site
> many times over. ECR storage for one ~300 MB image is a few cents/month after
> the first-year free 500 MB; CloudWatch Logs have a 5 GB free tier. Nothing runs
> (or bills) while no one is visiting.

---

## 0. One-time: tools

```bash
brew install awscli
brew install hashicorp/tap/terraform   # or download from developer.hashicorp.com
# Docker Desktop must be running for the image build.
```

## 1. AWS account + credentials

1. Sign up at <https://aws.amazon.com> (needs a card).
2. **Billing → Budgets → Create budget** → a **$5 cost budget** with an email
   alert. Do this first, even though this stack should stay free.
3. **IAM → Users → Create user** (`nate-cli`) → attach `AdministratorAccess` →
   **Security credentials → Create access key → CLI**.

```bash
aws configure --profile solana     # paste key + secret, region, "json"
aws sts get-caller-identity --profile solana
export AWS_PROFILE=solana           # every command below uses this
```

## 2. Terraform variables

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# edit: set aws_region to match `aws configure`, set github_repo,
#       optionally birdeye_api_key
terraform init
```

## 3. Create ECR, then push the first image

Lambda needs an image to exist before the function can be created, so provision
the registry first:

```bash
terraform apply -target=aws_ecr_repository.app      # review, "yes"

AWS_REGION=$(terraform output -raw aws_region 2>/dev/null || echo us-east-1)
ECR_URL=$(terraform output -raw ecr_repository_url)

aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "${ECR_URL%/*}"

cd ..
# --platform linux/amd64 matters on Apple Silicon — the Lambda function is x86_64.
docker build --platform linux/amd64 -f Dockerfile.lambda -t "$ECR_URL:latest" .
docker push "$ECR_URL:latest"
cd terraform
```

## 4. Provision everything else

```bash
terraform apply        # review, "yes"
terraform output
```

Then open it:

```bash
URL=$(terraform output -raw function_url)
curl -s "${URL}healthz"        # {"status":"ok"}
open "$URL"                    # the dashboard
```

(The Function URL already ends in `/`.)

## 5. Wire up CI/CD

GitHub repo → **Settings → Secrets and variables → Actions**:

| Kind     | Name           | Value                                           |
|----------|----------------|------------------------------------------------|
| Secret   | `AWS_ROLE_ARN` | `terraform output -raw github_actions_role_arn` |
| Variable | `AWS_REGION`   | your region, only if not `us-east-1`            |

Every push to `main` touching `app/`, `requirements.txt`, or `Dockerfile.lambda`
now rebuilds the image and updates the function. Trigger it once from the
**Actions** tab (`deploy` → *Run workflow*) to confirm.

## 6. Tear down

```bash
cd terraform
terraform destroy
```

`force_delete` is set on the ECR repo so stored images don't block it.

---

## Trade-offs vs. always-on

| | This (Lambda) | ECS Fargate + ALB |
|---|---|---|
| Cost idle | $0 | ~$25/mo |
| Cold start | ~1–2 s after idle | none |
| Resume phrasing | "serverless on AWS Lambda" | "containerized service on ECS Fargate" |

Both are legitimate. The Fargate version lives in this repo's history (PR #1,
first commit on the `feat/aws-web-service` branch) if you ever want it.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| `terraform apply` — `ImageNotFound` / `source image ... does not exist` | You skipped step 3. Push an image to ECR first, then re-apply. |
| Function URL returns 500 | `aws logs tail /aws/lambda/solana-token-analyzer --follow --region <region>` |
| `Runtime.InvalidEntrypoint` / exec format error | Image built for arm64. Rebuild with `--platform linux/amd64`. |
| CI: `Not authorized to perform sts:AssumeRoleWithWebIdentity` | `github_repo` in `terraform.tfvars` ≠ `owner/name`, or wrong `AWS_ROLE_ARN` secret. |
| `EntityAlreadyExists: ...oidc-provider/token.actions.githubusercontent.com` | Account already has the GitHub OIDC provider. `terraform import aws_iam_openid_connect_provider.github arn:aws:iam::<ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com` then re-apply. |
| First request very slow | Cold start pulling the image. Subsequent requests are fast; it re-idles after ~10–15 min. |
