"""Certificate-authenticated Bedrock client; no process-wide AWS credentials."""
from datetime import datetime, timezone, timedelta
import json
import re
import threading
from urllib.parse import urlparse, quote
import ssl
from urllib.request import Request, urlopen

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from jsonschema import Draft202012Validator, FormatChecker


def closed_schema(schema):
    """Close object schemas for Bedrock without silently discarding constraints."""
    if isinstance(schema, list):
        return [closed_schema(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out = dict(schema)
    for key in ("properties", "$defs", "definitions", "patternProperties"):
        if key in out:
            out[key] = {k: closed_schema(v) for k, v in out[key].items()}
    for key in ("items", "prefixItems", "anyOf", "oneOf", "allOf", "not", "if", "then", "else", "additionalProperties"):
        if key in out:
            out[key] = closed_schema(out[key])
    if out.get("type") == "object" or "properties" in out:
        if out.get("additionalProperties", False) is not False:
            raise ValueError("Bedrock structured output does not support open object schemas")
        out["additionalProperties"] = False
    return out


class BedrockClient:
    def __init__(self, data):
        self.data = dict(data)
        self._lock = threading.Lock()
        self._client = None
        self._expiry = datetime.min.replace(tzinfo=timezone.utc)

    def _fetch_credentials(self):
        d = self.data
        endpoint = d["cred_endpoint"].strip().rstrip("/")
        if "://" not in endpoint:
            endpoint = "https://" + endpoint
        url = urlparse(endpoint)
        if (url.scheme != "https" or not re.fullmatch(r"[a-z0-9-]+\.credentials\.iot\.[a-z0-9-]+\.amazonaws\.com(?:\.cn)?", url.hostname or "")
                or url.path or url.params or url.query or url.fragment or url.username or url.password or url.port not in (None, 443)):
            raise ValueError("Expected an AWS IoT HTTPS credential-provider endpoint")
        context = ssl.create_default_context(cafile=d["ca_path"])
        context.load_cert_chain(d["cert_path"], d["key_path"])
        request = Request(endpoint + "/role-aliases/" + quote(d["role_alias"], safe="") + "/credentials",
                          headers={"x-amzn-iot-thingname": d["thing_name"]})
        from urllib.request import build_opener, HTTPSHandler, HTTPRedirectHandler
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        with build_opener(HTTPSHandler(context=context), NoRedirect()).open(request, timeout=15) as response:
            c = json.load(response)["credentials"]
        expiry = datetime.fromisoformat(c["expiration"].replace("Z", "+00:00"))
        if expiry <= datetime.now(timezone.utc):
            raise ValueError("IoT credential response is expired")
        return c, expiry

    def _get_client(self):
        with self._lock:
            if self._client is None or datetime.now(timezone.utc) >= self._expiry - timedelta(minutes=5):
                c, expiry = self._fetch_credentials()
                self._client = boto3.client("bedrock-runtime", region_name=self.data["region"],
                    aws_access_key_id=c["accessKeyId"], aws_secret_access_key=c["secretAccessKey"],
                    aws_session_token=c["sessionToken"], config=Config(connect_timeout=10, read_timeout=150,
                        retries={"mode":"standard", "total_max_attempts":2}))
                self._expiry = expiry
            return self._client

    def generate(self, instructions, schema=None):
        args = {"modelId": self.data["model_id"], "messages":[{"role":"user","content":[{"text":instructions}]}],
                "inferenceConfig":{"maxTokens":int(self.data.get("max_tokens", 2048))}}
        if schema is not None:
            schema = closed_schema(schema)
            Draft202012Validator.check_schema(schema)
            args["outputConfig"] = {"textFormat":{"type":"json_schema","structure":{"jsonSchema":{
                "name":"ha_task_result", "schema":json.dumps(schema, ensure_ascii=False, sort_keys=True)}}}}
        client = self._get_client()
        try:
            result = client.converse(**args)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") not in ("ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId"):
                raise
            with self._lock:
                if self._client is client:
                    self._client = None
            result = self._get_client().converse(**args)
        if result.get("stopReason") not in ("end_turn", "stop_sequence"):
            raise ValueError("Bedrock did not complete the response: " + str(result.get("stopReason")))
        text = "".join(block["text"] for block in result["output"]["message"]["content"] if "text" in block)
        if not text.strip():
            raise ValueError("Bedrock returned no text")
        if schema is None:
            return text
        parsed = json.loads(text)
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(parsed)
        return parsed
