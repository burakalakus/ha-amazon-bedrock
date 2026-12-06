# Amazon Bedrock AI Task for Home Assistant

Standalone custom integration for HA 2026.11.3. Uses AWS IoT certificate authentication, reusing AWS Transcribe settings when available. Default model `global.anthropic.claude-opus-5-5` in `eu-west-1`, alias `HomeAssistantBedrockAlias`. Global inference is not EU-only. No permanent AWS keys, no changes to Polly or Transcribe.

## Installation
Install this repository as a custom integration in Marketplace, or copy `custom_components/amazon_bedrock` into `/config/custom_components`. Restart HA, then add Amazon Bedrock from Settings > Devices & services. Select existing Transcribe entry, or enter certificate paths manually if unavailable. Setup runs a synthetic paid inference. Ensure the IAM role permits the selected global inference profile and required foundation model resources.

## Test
Use `ai_task.generate_data` with `entity_id: ai_task.amazon_bedrock`, a task name and instructions. Structured output uses Bedrock Converse JSON Schema and local validation. Only text/data generation is supported; no attachments, conversation, streaming or tool execution.

## Rollback
Remove only the Amazon Bedrock config entry and component, then restart HA. Keep shared certificates and voice integrations intact.

Initial prototype; actual installation and AWS inference require device validation.
