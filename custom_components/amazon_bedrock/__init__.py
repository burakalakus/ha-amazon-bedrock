"""Amazon Bedrock integration."""
from homeassistant.const import Platform
from .client import BedrockClient

PLATFORMS = [Platform.AI_TASK]

async def async_setup_entry(hass, entry):
    entry.runtime_data = BedrockClient(entry.data)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
