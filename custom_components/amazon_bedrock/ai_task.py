"""Native text and structured data generation."""
import probatio
from homeassistant.components import ai_task
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from botocore.exceptions import ClientError

PARALLEL_UPDATES = 0

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([BedrockTask(entry)])

class BedrockTask(ai_task.AITaskEntity):
    _attr_name = "Amazon Bedrock"
    _attr_supported_features = ai_task.AITaskEntityFeature.GENERATE_DATA

    def __init__(self, entry):
        self._attr_unique_id = entry.entry_id
        self._entry = entry

    async def _async_generate_data(self, task, chat_log):
        if task.attachments or task.llm_api is not None:
            raise HomeAssistantError("This provider supports text tasks only, without Home Assistant tool access")
        try:
            schema = None if task.structure is None else probatio.to_openapi(
                task.structure, custom_serializer=llm.selector_serializer, openapi_version="3.1.0")
            data = await self.hass.async_add_executor_job(self._entry.runtime_data.generate, task.instructions, schema)
        except ClientError as exc:
            raise HomeAssistantError("Bedrock request failed: " + str(exc.response.get("Error", {}).get("Code", "AWS error"))) from None
        except Exception as exc:
            raise HomeAssistantError("Bedrock task failed (" + type(exc).__name__ + "); check credentials, model and schema") from None
        return ai_task.GenDataTaskResult(conversation_id=chat_log.conversation_id, data=data)
