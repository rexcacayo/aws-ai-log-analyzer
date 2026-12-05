# ADR-001: Laboratory CloudWatch Security Controls

## Status

Accepted for the synthetic-data laboratory only.

## Context

The AWS AI Log Analyzer MVP operates under a
monthly budget target of USD 5.

The laboratory does not process production logs
or sensitive operational information.

## Decisions

### CKV_AWS_338: Log retention

CloudWatch log retention is limited to three days.

Rationale:

- Minimize unnecessary data retention.
- Reduce storage exposure and potential costs.
- Support short-lived synthetic investigations.

### CKV_AWS_158: Customer-managed KMS encryption

Use default CloudWatch Logs encryption at rest.

Rationale:

- CloudWatch Logs provides encryption by default.
- The laboratory processes synthetic data only.
- Additional KMS infrastructure and permissions
  are outside the current MVP scope.

## Compensating Controls

- Dedicated laboratory log group.
- Restricted IAM runtime role.
- Mandatory permissions boundary.
- No production log ingestion.
- Read-only analysis runtime.
- Infrastructure changes reviewed before deployment.

## Residual Risks

- Reduced historical investigation window.
- No customer-managed encryption key controls.

## Production Requirements

Before production adoption, reassess:

- Customer-managed KMS encryption.
- Key rotation and key access policies.
- Retention and compliance requirements.
- Data classification and privacy controls.

## Review Trigger

Reevaluate these exceptions before any production
deployment or ingestion of non-synthetic data.
