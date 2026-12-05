# Contracts

How the parts of Kaizen talk to each other. **Change the contract first, then the code.**
Every part reads from here; nothing in here depends on any part.

| File | Between | Format |
|---|---|---|
| `http/backend.yaml` | web (and anything outside) → backend | OpenAPI 3.1 (HTTP + JSON) |
| `http/ml.yaml` | backend → ml (internal only) | OpenAPI 3.1 (HTTP + JSON) |
| `mqtt/README.md` + `mqtt/schemas/` | firmware ↔ backend, through the MQTT broker | Topic names + JSON Schema |

Versioning: breaking changes get a new version (`/api/v2`, `kaizen/v2/...`). Additive
changes (a new optional field, a new endpoint) don't.

Generated code:
- TypeScript types for the web app: `cd web && npm run gen:api` (writes `src/lib/api/schema.d.ts`).
- Go and Python mirror the schemas by hand for now (small surface). Code generators
  (`oapi-codegen`, `datamodel-code-generator`) can be added when the API grows.
