"""Generate frontend types from FastAPI. Run from the repository root."""
from json import dumps
from pathlib import Path

from wasteflow.api import create_app


def identifier(name):
    return name.replace("-", "_")


def ts(schema):
    if "$ref" in schema:
        return identifier(schema["$ref"].split("/")[-1])
    if "const" in schema:
        return dumps(schema["const"])
    if "enum" in schema:
        return " | ".join(map(dumps, schema["enum"]))
    if "anyOf" in schema:
        return " | ".join(dict.fromkeys(map(ts, schema["anyOf"])))
    kind = schema.get("type")
    if kind == "array":
        if "prefixItems" in schema:
            return "[" + ", ".join(map(ts, schema["prefixItems"])) + "]"
        return "Array<" + ts(schema["items"]) + ">"
    if kind == "object":
        if "properties" in schema:
            required = schema.get("required", [])
            return "{ " + "; ".join(
                dumps(name) + ("" if name in required else "?") + ": " + ts(value)
                for name, value in schema["properties"].items()
            ) + " }"
        extra = schema.get("additionalProperties")
        return "Record<string, " + (ts(extra) if isinstance(extra, dict) else "unknown") + ">"
    return {"integer": "number", "number": "number", "string": "string",
            "boolean": "boolean", "null": "null"}.get(kind, "unknown")


spec = create_app().openapi()
# Response schemas describe actual serialized values, including defaulted dataclass fields.
# Keep defaults optional in input models accepted by FastAPI.
inputs = {"PredictionRequest", "RunRequest", "ScenarioRequest", "Scenario", "Algorithms", "GASettings",
          "ACOSettings", "TruckChange", "AreaScale", "ExperimentRequest", "BenchmarkRequest",
          "AnnExplainRequest", "EnvironmentRequest", "FuelFactors"}
lines = ["// Generated from FastAPI OpenAPI by frontend/scripts/generate-contract.py.", ""]
for name, schema in sorted(spec["components"]["schemas"].items()):
    if name not in inputs and not name.endswith("-Input") and "properties" in schema:
        schema = {**schema, "required": list(schema["properties"])}
    lines.append(f"export type {identifier(name)} = {ts(schema)}")
lines.extend(["", "export interface Routes {"])
for path, methods in spec["paths"].items():
    for method, operation in methods.items():
        response = operation["responses"].get("200", operation["responses"].get("201"))
        schema = response.get("content", {}).get("application/json", {}).get("schema", {})
        body = operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
        key = f"{method.upper()} {path.removeprefix('/api/v1')}"
        lines.append(f"  {dumps(key)}: {{ response: {ts(schema)}; body: {ts(body) if body else 'never'} }}")
lines.extend(["}", ""])
Path("frontend/src/api/schema.generated.ts").write_text("\n".join(lines))
