# Frontend MCP Server

![Architecture diagram](frontend-mcp.drawio.png)

MCP server for frontend code generation with Gemini image tools. This repo is designed to run on Cloud Run.

## Credits

Frontend design instructions are based on the `frontend-design` plugin from the `claude-code` repository, with local modifications:
https://github.com/anthropics/claude-code/tree/main/plugins/frontend-design

## How It Works

This MCP server exposes a small set of tools under the MCP name `frontend-mcp`. Clients call `tools/list` to discover capabilities and `tools/call` to execute them.

Core tools:
- `frontend_contract_get` returns the frontend contract (stack, design system, IDs, and accessibility rules).
- `frontend_contract_validate_and_patch` validates files against the contract and can return patched content.
- `frontend_docs_update` generates updates for `/docs` (contract summary, ID map, changelog entries).
- `gemini_image_generate` calls Gemini image models, saves the image, and returns metadata about the result.

Image generation behavior:
- Builds a Gemini `generateContent` request and supports constraints like no logos/text, palette, aspect ratio, size, and a light/dark theme hint.
- On Cloud Run, images are saved to GCS and the tool returns a short-lived signed URL for download.
- The response never returns raw base64 image data to avoid context bloat ## I learned the hard way. ##

## Deployment (Cloud Run)

Prerequisites:
- GCP project with Cloud Run, Cloud Build, and Secret Manager enabled.
- Secret Manager entries: `GEMINI_API_KEY` (Gemini API key), `MCP_BEARER_TOKEN` (token required by clients)
- A GCS bucket for image persistence (private bucket; Cloud Run will issue signed URLs)

### Cloud Build (recommended)

This repo includes `cloudbuild.yaml` and is intended to deploy on push to the `prod` branch.

1. Create secrets (example):

```bash
gcloud secrets create GEMINI_API_KEY --data-file=gemini_api_key.txt
gcloud secrets create MCP_BEARER_TOKEN --data-file=mcp_bearer_token.txt
```

2. Create a Cloud Build trigger to run `cloudbuild.yaml` on `prod`.
3. Push to `prod` to build and deploy.

Cloud Run defaults in `cloudbuild.yaml`:
- Service: `mcp-server`
- Region: `us-central1`
- Secrets mapped to env vars: `GEMINI_API_KEY`, `MCP_BEARER_TOKEN`

The Cloud Run service URL is used in client configs below.

## Image Storage and Signed URLs (Cloud Run)

The `gemini_image_generate` tool stores images in GCS and returns a short-lived signed URL so clients can download the image directly.

Flow:
1. Cloud Run generates the image.
2. The image is uploaded to a private GCS bucket.
3. Cloud Run generates a V4 signed URL and includes it in the tool response.

Required env vars:
- `MCP_GCS_FALLBACK_BUCKET` (GCS bucket name for image storage)
- `MCP_SIGNED_URL_EXPIRATION` (seconds, default `300`)

If `MCP_GCS_FALLBACK_BUCKET` is not set, the default bucket name is `mcp-image-fallback`.
Set these env vars on the Cloud Run service (or extend the Cloud Build deploy step to include them).

Required IAM for the Cloud Run service account:
- Permission to upload objects to the bucket (e.g. `roles/storage.objectAdmin` on the bucket).
- Permission to sign URLs via IAM Credentials (e.g. `roles/iam.serviceAccountTokenCreator` on the service account).

The tool response includes:
- `download_url` (signed URL)
- `download_expires_in_seconds`

## Tools

| Tool | Purpose |
|------|---------|
| `frontend_contract_get` | Get frontend stack/design rules |
| `frontend_contract_validate_and_patch` | Validate code against contract |
| `frontend_docs_update` | Update /docs without token inflation |
| `gemini_image_generate` | Generate images via Gemini API |

## Client Configuration

The MCP config files are gitignored. Create your own based on these templates and point the `url` to your Cloud Run service URL.

### For Codex CLI (`mcp-config.toml`)

After updating to `codexcli` v0.98.0, the `config.toml` MCP syntax changed. Use this format:

```toml
[mcp_servers.frontend-mcp]
url = "<YOUR-CLOUD-RUN-URL>"
http_headers = { "Authorization" = "Bearer <YOUR-MCP-BEARER-TOKEN>" }
```

Legacy format (pre-v0.98.0):

```toml
[mcp.frontend-mcp]
type = "remote"
url = "<YOUR-CLOUD-RUN-URL>"

[mcp.frontend-mcp.headers]
Authorization = "Bearer <YOUR-MCP-BEARER-TOKEN>"
```

### For OpenCode (`mcp-config.json`)

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "frontend-mcp": {
      "type": "remote",
      "url": "<YOUR-CLOUD-RUN-URL>",
      "headers": {
        "Authorization": "Bearer <YOUR-MCP-BEARER-TOKEN>"
      }
    }
  }
}
```

## Authentication

The Cloud Run service can be publicly reachable, but the MCP server enforces bearer token auth. Clients must send the `Authorization: Bearer <MCP_BEARER_TOKEN>` header.

## Tests

```bash
cd MCP
pytest tests/ -v
```
