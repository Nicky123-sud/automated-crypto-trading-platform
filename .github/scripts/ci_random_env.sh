#!/usr/bin/env sh
# S2-11: a throwaway compose .env for one CI job: every value is random, generated per run, written
# only to infra/compose/.env on the runner (git-ignored) and never printed. The same values the
# `stack` job generates inline.
set -eu
for k in POSTGRES_PASSWORD API_DB_PASSWORD RISK_DB_PASSWORD FREQTRADE_API_USERNAME FREQTRADE_API_PASSWORD FREQTRADE_JWT_SECRET; do
  echo "$k=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
done
echo "TOTP_KEK=$(python3 -c 'import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())')"
echo "AUTH_HMAC_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
echo "PII_KEK=$(python3 -c 'import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())')"
# TD-17 (S4-02, on main since #194): compose requires the risk service's caller key too.
echo "RISK_SERVICE_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
