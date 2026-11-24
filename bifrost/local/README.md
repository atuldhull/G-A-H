# Local Bifrost / Ollama acceptance

This separate stack serves only `qwen2.5-coder:7b`. Both published ports bind to
`127.0.0.1`; the services share a network namespace so their upstream connection
also uses loopback. Images are pinned by digest. The CPU-only Ollama image is
maintained by [alpine-docker/ollama](https://github.com/alpine-docker/ollama).
It is a separate distribution from the upstream GPU-enabled Ollama image.
Ollama listens on container interfaces so Docker's published port works; only
localhost is published on the Windows host.

Inference requires the generated local virtual key. Management/log access uses
a separate administrator password. Neither credential belongs in source control.
The local key permits only the configured Ollama model, and retries are disabled.
`OLLAMA_NO_CLOUD=1` and a 32768-token context are set on the daemon.

Create an environment file **outside this repository** containing randomly
generated `BF_VK_LOCAL` (with prefix `sk-bf-`) and `BF_ADMIN_PASSWORD` values.
Keep that file private. This acceptance stack does not replace existing user
credentials or enroll an existing production ledger.

From the repository root, with `$KeyFile` pointing to that environment file:

```powershell
docker compose --env-file "$KeyFile" -f bifrost/local/compose.yaml up -d
docker compose --env-file "$KeyFile" -f bifrost/local/compose.yaml exec -T ollama ollama pull qwen2.5-coder:7b
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:11434/api/generate -ContentType application/json -Body '{"model":"qwen2.5-coder:7b","stream":false,"keep_alive":-1}' -TimeoutSec 600
```

The model download is approximately 4.7 GB and persists in a named volume.
Warm the model after starting/restarting the daemon. CPU loading can exceed the
agent's 120-second request timeout. The empty operator request loads weights
without task text, and `OLLAMA_KEEP_ALIVE=-1` keeps them resident until shutdown.
The empty local catalogs deliberately omit cloud models and cloud price feeds;
they are not a source of benchmark cost claims. Local file catalog configuration
is supported by [Bifrost](https://github.com/maximhq/bifrost/issues/5755).
Client logging/authentication and provider/governance configuration follow the
[Bifrost configuration reference](https://github.com/maximhq/bifrost/tree/dev/docs/deployment-guides/config-json).

Run the acceptance phases using an installed Python 3.12+ with this project's
dependencies. Choose a **new** `$Evidence` directory outside the repository.
`send` uses disposable sealed state with an ephemeral HMAC vault and real local
HTTP transports. It never mocks provider responses. `export` is a separate
operator process that reads actual Bifrost logs using the administrator password.
It retains only routing and correlation metadata, excluding message content.

```powershell
python scripts/live_acceptance.py send --directory "$Evidence" --key-file "$KeyFile"
# Allow Bifrost's asynchronous log writer to flush before exporting.
python scripts/live_acceptance.py export --directory "$Evidence" --key-file "$KeyFile"
python scripts/live_acceptance.py audit --directory "$Evidence"
```

The final phase exits successfully only when the real inference, authentication,
local blob/show probes, cloud-model and web denials, public canary block, local
socket observations, sealed-state verification, and independently correlated
gateway audit all pass. Missing records fail acceptance; export can be repeated
after the log writer flushes without sending another inference.

`acceptance.json` is the result. Preserve the disposable state and sanitized
client/gateway artifacts alongside it. This is a local security acceptance test,
not the 270-run benchmark, a production doctor attestation, or a demo recording.
