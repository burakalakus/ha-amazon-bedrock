"""Set up IoT certificate authentication without displaying imported values."""
import voluptuous as vol
from homeassistant import config_entries
from botocore.exceptions import ClientError
from .const import DOMAIN, DEFAULT_ALIAS, DEFAULT_MODEL, DEFAULT_REGION, CERT_FIELDS
from .client import BedrockClient

class BedrockConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        sources = [e for e in self.hass.config_entries.async_entries("aws_transcribe")
                   if all(e.data.get(k) for k in CERT_FIELDS)]
        if sources:
            return await self.async_step_reuse(user_input)
        return await self.async_step_manual(user_input)

    def _model_fields(self, data):
        return {vol.Required("role_alias", default=data.get("role_alias", DEFAULT_ALIAS)): str,
                vol.Required("region", default=data.get("region", DEFAULT_REGION)): str,
                vol.Required("model_id", default=data.get("model_id", DEFAULT_MODEL)): str,
                vol.Required("max_tokens", default=data.get("max_tokens", 2048)): vol.All(vol.Coerce(int), vol.Range(min=128,max=16384))}

    async def _validate(self, data):
        try:
            await self.hass.async_add_executor_job(BedrockClient(data).generate, "Reply with exactly OK.")
        except ClientError as exc:
            return "access_denied" if exc.response.get("Error", {}).get("Code") in ("AccessDeniedException", "AccessDenied") else "cannot_connect"
        except Exception:
            return "cannot_connect"
        return None

    async def async_step_reuse(self, user_input=None):
        entries = {e.entry_id:e for e in self.hass.config_entries.async_entries("aws_transcribe") if all(e.data.get(k) for k in CERT_FIELDS)}
        errors = {}
        if user_input is not None:
            source = entries.get(user_input.get("source"))
            if source:
                data = {k:source.data[k] for k in CERT_FIELDS} | {k:v for k,v in user_input.items() if k != "source"}
                if not (error := await self._validate(data)):
                    await self.async_set_unique_id(data["region"] + ":" + data["model_id"] + ":" + data["role_alias"])
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title="Amazon Bedrock", data=data)
                errors["base"] = error
            else:
                errors["base"] = "cannot_connect"
        if not entries:
            return await self.async_step_manual()
        fields = {vol.Required("source", default=next(iter(entries))): vol.In({k:e.title for k,e in entries.items()})}
        fields.update(self._model_fields(user_input or {}))
        return self.async_show_form(step_id="reuse", data_schema=vol.Schema(fields), errors=errors)

    async def async_step_manual(self, user_input=None):
        errors = {}
        if user_input is not None:
            if not (error := await self._validate(user_input)):
                await self.async_set_unique_id(user_input["region"] + ":" + user_input["model_id"] + ":" + user_input["role_alias"])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Amazon Bedrock", data=user_input)
            errors["base"] = error
        fields = {vol.Required(k): str for k in CERT_FIELDS}
        fields.update(self._model_fields(user_input or {}))
        return self.async_show_form(step_id="manual", data_schema=vol.Schema(fields), errors=errors)
