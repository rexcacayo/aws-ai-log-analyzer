# AWS AI Log Analyzer

AI-powered log analysis for AWS environments,
designed with security, observability and FinOps
principles in mind.

## Project Goals

- Analyze AWS logs using generative AI.
- Identify patterns and operational anomalies.
- Generate evidence-based root cause hypotheses.
- Reduce incident investigation time.
- Control cloud infrastructure costs.
- Provide reproducible deployments with Terraform.

## Technology Stack

- Python 3.12
- Amazon Bedrock
- Amazon CloudWatch Logs Insights
- Terraform
- AWS SDK for Python (Boto3)
- GitHub Actions
- WSL2 / Ubuntu

## Architecture Principles

- Infrastructure as Code
- FinOps by Design
- Security by Design
- Least Privilege
- Local-first development
- Human in the Loop

## Execution Modes

| Mode | Logs | AI |
|------|------|----|
| Local | Synthetic | Mock |
| Hybrid | Synthetic | Amazon Bedrock |
| AWS | CloudWatch | Amazon Bedrock |

## Project Status

Under active development.

Current milestone: v0.1.0 - Project Foundation.

## FinOps

Target development budget: USD 5 per month.

No AWS resources are required for local development.
