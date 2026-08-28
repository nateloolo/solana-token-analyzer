# Solana Token Analyzer

Aggregates liquidity, market cap, price trend, transaction flow, and **rug-pull
risk** for a list of Solana tokens from three public APIs — and serves it either
as a terminal dashboard or a containerized web service on AWS.

- **Data:** [DexScreener](https://dexscreener.com) (liquidity, market cap, volume, 1h/6h/24h price change),
  [RugCheck](https://rugcheck.xyz) (risk flags → LOW/MEDIUM/HIGH), and
  [Birdeye](https://birdeye.so) (optional 24h price sparkline, needs a free key).
- **Risk score:** combines the RugCheck report with heuristics for low liquidity,
  heavy sell pressure, and mutable/unlocked metadata into one label.

```
app/analyzer.py       ← shared fetch + risk-scoring core (transport-agnostic)
app/main.py           ← FastAPI web service  (GET / , /api/tokens , /healthz)
app/lambda_handler.py ← Mangum adapter so the same app runs on AWS Lambda
solana_chart.py       ← Rich terminal dashboard
Dockerfile            ← container for local / self-hosted runs
Dockerfile.lambda     ← container image for AWS Lambda
terraform/            ← AWS: ECR + Lambda + Function URL + IAM + logs  (~$0 to run)
.github/workflows     ← build → push to ECR → update the Lambda on every push to main
```

## Run the CLI

```bash
pip install -r requirements.txt
python solana_chart.py          # prompts for an optional Birdeye key
```

Set `TOKEN_ADDRESSES=addr1,addr2,...` in the environment to change the token list.

## Run the web service locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
# or: docker compose up --build
open http://localhost:8080
```

| Env var             | Purpose                                             |
|---------------------|----------------------------------------------------|
| `TOKEN_ADDRESSES`   | comma-separated mint addresses (default: 5 tokens)  |
| `BIRDEYE_API_KEY`   | optional; enables the 24h sparkline                 |
| `CACHE_TTL_SECONDS` | in-memory cache for upstream calls (default 60)     |

## Deploy to AWS

Serverless: a Lambda container image behind a Lambda Function URL, provisioned
with Terraform, shipped by GitHub Actions. Runs for ~$0 on the Lambda free tier.
Full walkthrough — including AWS account setup — in [`DEPLOY.md`](DEPLOY.md).

## Disclaimer

Educational purposes only. Not financial advice. Data comes from public
third-party APIs and is not guaranteed to be accurate or complete.
