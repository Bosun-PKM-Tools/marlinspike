#!/usr/bin/env bash
# Marlinspike one-command self-host installer
# Usage: curl -fsSL <url>/install.sh | bash
# Or:    bash install.sh
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()    { echo -e "${GREEN}[marlinspike]${NC} $*"; }
warn()    { echo -e "${YELLOW}[marlinspike]${NC} $*"; }
error()   { echo -e "${RED}[marlinspike]${NC} $*" >&2; exit 1; }

# ── Prerequisites ─────────────────────────────────────────────────────────────
command -v docker >/dev/null 2>&1 || error "Docker is required. Install from https://docs.docker.com/get-docker/"
docker compose version >/dev/null 2>&1 || error "Docker Compose v2 required ('docker compose', not 'docker-compose')."

# ── Directories ───────────────────────────────────────────────────────────────
INSTALL_DIR="${MARLINSPIKE_INSTALL_DIR:-$HOME/.marlinspike}"
DATA_DIR="$INSTALL_DIR/data"
info "Install dir: $INSTALL_DIR"

mkdir -p "$DATA_DIR/queue" "$DATA_DIR/output" "$DATA_DIR/corpus" "$DATA_DIR/logs"

# ── .env ─────────────────────────────────────────────────────────────────────
ENV_FILE="$INSTALL_DIR/.env"
if [ ! -f "$ENV_FILE" ]; then
    info "Generating .env …"
    API_TOKEN=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))" 2>/dev/null || openssl rand -base64 32 | tr -d '=/+')
    cat > "$ENV_FILE" <<EOF
MARLINSPIKE_PORT=4823
MARLINSPIKE_WORKERS=2
MARLINSPIKE_LOCAL_ONLY=true
MARLINSPIKE_API_TOKEN=${API_TOKEN}
EOF
    info ".env written (API token generated)"
else
    warn ".env already exists — skipping generation"
fi

# ── Copy compose file if running from source ──────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/docker-compose.yml" ]; then
    cp "$SCRIPT_DIR/docker-compose.yml" "$INSTALL_DIR/docker-compose.yml"
    cp "$SCRIPT_DIR/Dockerfile" "$INSTALL_DIR/Dockerfile" 2>/dev/null || true
    # Copy src for build context
    rsync -a --exclude='.git' --exclude='__pycache__' --exclude='*.egg-info' \
        "$SCRIPT_DIR/src" "$SCRIPT_DIR/pyproject.toml" "$SCRIPT_DIR/requirements.txt" \
        "$INSTALL_DIR/" 2>/dev/null || true
fi

# ── Build ────────────────────────────────────────────────────────────────────
info "Building Marlinspike image…"
cd "$INSTALL_DIR"

# Bind data dir
sed -i.bak "s|marlinspike_data:|# managed below\n  marlinspike_data:|g" docker-compose.yml 2>/dev/null || true
docker compose --env-file "$ENV_FILE" build --quiet

# ── Start ────────────────────────────────────────────────────────────────────
info "Starting Marlinspike…"
docker compose --env-file "$ENV_FILE" up -d

# ── Health wait ──────────────────────────────────────────────────────────────
info "Waiting for health check…"
PORT=$(grep MARLINSPIKE_PORT "$ENV_FILE" | cut -d= -f2 | tr -d ' ')
PORT="${PORT:-4823}"
RETRIES=12
for i in $(seq 1 $RETRIES); do
    if curl -sf "http://localhost:${PORT}/health" >/dev/null 2>&1; then
        break
    fi
    [ "$i" -eq "$RETRIES" ] && error "Health check failed after ${RETRIES} attempts."
    sleep 5
done

# ── Summary ───────────────────────────────────────────────────────────────────
API_TOKEN=$(grep MARLINSPIKE_API_TOKEN "$ENV_FILE" | cut -d= -f2 | tr -d ' ')
echo ""
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${GREEN}  Marlinspike is running!${NC}"
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo "  API:       http://localhost:${PORT}"
echo "  Health:    http://localhost:${PORT}/health"
echo "  Token:     ${API_TOKEN}"
echo "  Data:      ${DATA_DIR}"
echo "  Logs:      docker compose -f ${INSTALL_DIR}/docker-compose.yml logs -f"
echo ""
echo "  Parse a file:  POST /parse  { \"url\": \"...\", \"format\": \"auto\" }"
echo ""
