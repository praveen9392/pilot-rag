# US-007: Configure with YAML, env vars and overrides

**As** a developer, **I want** one validated config file with environment
overrides **so that** the same file works in development and CI.

## Acceptance criteria

1. Unknown keys and unsupported `version` values are rejected; all field errors
   are reported together with their paths (unknown provider or strategy names also
   get "did you mean" hints).
2. Precedence (highest first): `PILOTRAG__SECTION__KEY` env vars, the
   `overrides` argument, the YAML file, model defaults.
3. `${NAME}` references are resolved from the environment; a missing variable is
   a configuration error naming the variable.
4. Secret-named options are held as `SecretStr` and never printed.
5. The machine-readable envelope schema is available at
   [config.schema.json](../../api-reference/openapi/config.schema.json).

Reference: [configuration.md](../../development/configuration.md).
