#!/usr/bin/env bash
# =============================================================================
#  🧪 WeltAtlasServer – Mock-PVE-Harness
#  Testet install/weltatlas.sh End-to-End gegen gemockte Proxmox-Befehle
#  (pct, qm, pvesm, pveam, pvesh, curl, dpkg, sleep) – ohne echten Host.
#  Aufruf:  bash harness/run.sh      (Exit 0 = alle Cases grün)
# =============================================================================
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
INSTALLER="$REPO_ROOT/install/weltatlas.sh"
[[ -f "$INSTALLER" ]] || { echo "✘ Installer fehlt: $INSTALLER"; exit 1; }

WORK_DIR="$(mktemp -d /tmp/weltatlas-harness.XXXXXX)"
KEEP="${HARNESS_KEEP:-0}"
cleanup() {
  if [[ "$KEEP" == "1" ]]; then echo "(Behalten: $WORK_DIR)"; else rm -rf "$WORK_DIR"; fi
}
trap cleanup EXIT

STATE="$WORK_DIR/state"
BIN="$WORK_DIR/bin"
mkdir -p "$STATE" "$BIN"
export MOCK_STATE_DIR="$STATE"

PASS=0
FAIL=0
LAST_OUT=""
LAST_RC=0

pass() { PASS=$((PASS + 1)); echo "  ✔ $1"; }
fail() { FAIL=$((FAIL + 1)); echo "  ✘ $1${2:+ — $2}"; }
expect_contains() { if [[ "$LAST_OUT" == *"$2"* ]]; then pass "$1"; else fail "$1" "fehlt: $2"; fi; }
expect_not_contains() { if [[ "$LAST_OUT" != *"$2"* ]]; then pass "$1"; else fail "$1" "unerwartet enthalten: $2"; fi; }
expect_file_contains() { if [[ -f "$2" && "$(cat "$2" 2>/dev/null)" == *"$3"* ]]; then pass "$1"; else fail "$1" "Datei $2 enthält nicht: $3"; fi; }
expect_file_missing() { if [[ ! -e "$2" ]]; then pass "$1"; else fail "$1" "Datei sollte fehlen: $2"; fi; }

run_case() { # <name> <erwarteter_exit> <befehl...>
  local name="$1" expected="$2"
  shift 2
  set +e
  LAST_OUT=$(WELTATLAS_NO_LOG=1 MOCK_STATE_DIR="$STATE" "$@" 2>&1)
  LAST_RC=$?
  set -e
  if [[ "$LAST_RC" -eq "$expected" ]]; then
    pass "$name (exit $LAST_RC)"
  else
    fail "$name (exit $LAST_RC, erwartet $expected)" "$(printf '%s' "$LAST_OUT" | tail -n 8 | tr '\n' ' ')"
  fi
}

reset_state() {
  rm -rf "${STATE:?}"/*
  mkdir -p "$STATE"
}

make_existing_ct() { # <id> <name> [status] [port] [cores] [memory]
  echo "$2" > "$STATE/ct-$1.name"
  echo "${3:-running}" > "$STATE/ct-$1.status"
  echo "10.120.1.77" > "$STATE/ct-$1.ip"
  echo "local:8" > "$STATE/ct-$1.rootfs"
  echo "1" > "$STATE/ct-$1.onboot"
  echo "${4:-8794}" > "$STATE/ct-$1.port"
  echo "${5:-2}" > "$STATE/ct-$1.cores"
  echo "${6:-2048}" > "$STATE/ct-$1.memory"
}

set_existing_https() { # <id> <mode> [domain]
  printf 'HTTPS_MODE=%s\nHTTPS_DOMAIN=%s\n' "$2" "${3:-}" > "$STATE/ct-$1.env"
}

# ── Mock-Binaries ───────────────────────────────────────────────────────────
cat > "$BIN/pct" <<'MOCK'
#!/usr/bin/env bash
set -u
STATE="${MOCK_STATE_DIR:?}"
cmd="${1:-}"; shift || true
printf 'pct %s %s\n' "$cmd" "$*" >> "$STATE/calls.log"
case "$cmd" in
  list)
    echo "VMID       Status     Lock         Name"
    for f in "$STATE"/ct-*.name; do
      [[ -e "$f" ]] || continue
      id="${f##*/ct-}"; id="${id%.name}"
      st="stopped"; [[ -f "$STATE/ct-$id.status" ]] && st="$(cat "$STATE/ct-$id.status")"
      echo "$id        $st                 $(cat "$f")"
    done ;;
  status)
    id="${1:-}"
    if [[ -f "$STATE/ct-$id.name" ]]; then
      st="stopped"; [[ -f "$STATE/ct-$id.status" ]] && st="$(cat "$STATE/ct-$id.status")"
      echo "status: $st"; exit 0
    fi
    echo "Configuration file does not exist!" >&2; exit 255 ;;
  create)
    id="${1:-}"; shift || true
    if [[ -f "$STATE/create_fail" ]]; then echo "mock: pct create fehlgeschlagen" >&2; exit 1; fi
    printf '%s\n' "$*" > "$STATE/create-$id.args"
    hostname=""; rootfs=""; cores="2"; memory="2048"
    args=("$@")
    for ((i = 0; i < ${#args[@]}; i++)); do
      case "${args[$i]}" in
        --hostname) hostname="${args[$((i + 1))]:-}" ;;
        --rootfs)   rootfs="${args[$((i + 1))]:-}" ;;
        --cores)    cores="${args[$((i + 1))]:-2}" ;;
        --memory)   memory="${args[$((i + 1))]:-2048}" ;;
      esac
    done
    echo "$hostname" > "$STATE/ct-$id.name"
    echo "running" > "$STATE/ct-$id.status"
    echo "10.120.1.77" > "$STATE/ct-$id.ip"
    printf '%s\n' "$rootfs" > "$STATE/ct-$id.rootfs"
    echo "1" > "$STATE/ct-$id.onboot"
    echo "$cores" > "$STATE/ct-$id.cores"
    echo "$memory" > "$STATE/ct-$id.memory" ;;
  set)
    id="${1:-}"; shift || true
    printf 'set %s %s\n' "$id" "$*" >> "$STATE/set.log"
    if [[ "$*" == *"--onboot 1"* ]]; then echo "1" > "$STATE/ct-$id.onboot"; fi ;;
  start)
    id="${1:-}"; echo "running" > "$STATE/ct-$id.status" ;;
  stop)
    id="${1:-}"; echo "stopped" > "$STATE/ct-$id.status"; echo "stop $id" >> "$STATE/stop.log" ;;
  destroy)
    id="${1:-}"
    echo "destroy $*" >> "$STATE/destroy.log"
    rm -f "$STATE/ct-$id.name" "$STATE/ct-$id.status" "$STATE/ct-$id.ip" "$STATE/ct-$id.rootfs" "$STATE/ct-$id.onboot" "$STATE/ct-$id.port" "$STATE/ct-$id.cores" "$STATE/ct-$id.memory" ;;
  config)
    id="${1:-}"
    hostname="$(cat "$STATE/ct-$id.name" 2>/dev/null || echo weltatlas)"
    onboot="$(cat "$STATE/ct-$id.onboot" 2>/dev/null || echo 0)"
    rootfs_content="$(cat "$STATE/ct-$id.rootfs" 2>/dev/null || echo 'local:8')"
    cores="$(cat "$STATE/ct-$id.cores" 2>/dev/null || echo 2)"
    memory="$(cat "$STATE/ct-$id.memory" 2>/dev/null || echo 2048)"
    storage="${rootfs_content%%:*}"; size="${rootfs_content#*:}"
    echo "hostname: $hostname"
    echo "cores: $cores"
    echo "memory: $memory"
    echo "onboot: $onboot"
    echo "unprivileged: 1"
    echo "rootfs: ${storage}:vm-${id}-disk-0,size=${size}G"
    echo "features: nesting=1,keyctl=1" ;;
  exec)
    id="${1:-}"; shift || true; [[ "${1:-}" == "--" ]] && shift
    join="$*"
    if [[ "$join" == *"bash -s"* ]]; then : > "$STATE/ct-$id.env"; fi
    for a in "$@"; do
      case "$a" in
        APP_PORT=*) echo "${a#APP_PORT=}" > "$STATE/ct-$id.port"; echo "$a" >> "$STATE/ct-$id.env" ;;
        APP_IP=*|HTTPS_MODE=*|HTTPS_DOMAIN=*) echo "$a" >> "$STATE/ct-$id.env" ;;
      esac
    done
    case "$join" in
      *"cat /etc/weltatlas/https.conf"*)
        mode="$(sed -n 's/^HTTPS_MODE=//p' "$STATE/ct-$id.env" 2>/dev/null | tail -n1)"
        dom="$(sed -n 's/^HTTPS_DOMAIN=//p' "$STATE/ct-$id.env" 2>/dev/null | tail -n1)"
        if [[ -n "$mode" && "$mode" != "off" ]]; then
          printf 'mode=%s\ndomain=%s\n' "$mode" "$dom"
        fi ;;
      *"ip -4 -o addr"*)
        ip="$(cat "$STATE/ct-$id.ip" 2>/dev/null || echo 10.120.1.77)"
        echo "2: eth0    inet ${ip}/24 scope global eth0" ;;
      *"hostname -I"*) cat "$STATE/ct-$id.ip" 2>/dev/null || echo 10.120.1.77 ;;
      *"cat /etc/systemd/system/weltatlas.service"*)
        port="$(cat "$STATE/ct-$id.port" 2>/dev/null || echo 8794)"
        echo "[Unit]"
        echo "Description=WeltAtlas"
        echo "[Service]"
        echo "Environment=WELTATLAS_PORT=${port}"
        echo "Environment=WELTATLAS_BUILD=dev0000"
        echo "[Install]"
        echo "WantedBy=multi-user.target" ;;
      *"systemctl show -p Environment"*)
        port="$(cat "$STATE/ct-$id.port" 2>/dev/null || echo 8794)"
        echo "Environment=WELTATLAS_PORT=${port}" ;;
      *"systemctl is-active"*)
        [[ -f "$STATE/service_inactive" ]] && exit 3
        exit 0 ;;
      *"cat /opt/weltatlas/.build-id"*) cat "$STATE/build-id" 2>/dev/null || echo "dev0000" ;;
      *"journalctl"*|*"systemctl status"*|*"ss -ltnp"*) echo "(mock) $join" ;;
      *"bash -s"*)
        cat > "$STATE/inner-$id.sh"
        if bash -n "$STATE/inner-$id.sh" 2> "$STATE/inner-$id.syntax.err"; then
          echo "syntax-ok" > "$STATE/inner-$id.syntax"
        else
          echo "syntax-fail" > "$STATE/inner-$id.syntax"
        fi
        exit 0 ;;
      *) echo "(mock exec) $join" ;;
    esac ;;
  *) exit 0 ;;
esac
MOCK

cat > "$BIN/qm" <<'MOCK'
#!/usr/bin/env bash
STATE="${MOCK_STATE_DIR:?}"
if [[ "${1:-}" == "status" && -e "$STATE/vm-${2:-}" ]]; then
  echo "status: running"; exit 0
fi
exit 1
MOCK

cat > "$BIN/pvesm" <<'MOCK'
#!/usr/bin/env bash
echo "Name             Type     Status     Total (KiB)      Used (KiB) Available (KiB)        %"
case "${MOCK_PVESM:-host}" in
  thin)
    echo "local             dir     active        71126168        30000000        41126168   42.18%"
    echo "local-lvm     lvmthin     active       165195776        20000000       145195776   12.11%" ;;
  full)
    echo "local             dir     active        71126168        70000000         1126168   98.42%"
    echo "local-lvm     lvmthin     active       165195776       164000000         1195776   99.28%" ;;
  bytes)
    echo "local             dir     active     76000000000     30000000000     46000000000   39.47%"
    echo "local-lvm     lvmthin     inactive     90000000000     10000000000     80000000000   11.11%" ;;
  *)
    echo "local             dir     active        71126168        29658480        37808936   41.70%"
    echo "local-lvm     lvmthin     active       165195776       130934172        34261603   79.26%" ;;
esac
MOCK

cat > "$BIN/pveam" <<'MOCK'
#!/usr/bin/env bash
STATE="${MOCK_STATE_DIR:?}"
cmd="${1:-}"; shift || true
case "$cmd" in
  update) exit 0 ;;
  available)
    echo "system          debian-12-standard_12.12-1_amd64.tar.zst"
    echo "system          debian-13-standard_13.6-1_amd64.tar.zst"
    echo "system          debian-13-standard_13.6-1_arm64.tar.zst" ;;
  download)
    storage="${1:-local}"; tpl="${2:-}"
    mkdir -p "$STATE/templates"
    : > "$STATE/templates/$tpl"
    echo "downloading ${tpl}" ;;
  list)
    echo "NAME                                                         SIZE"
    for f in "$STATE"/templates/*; do
      [[ -e "$f" ]] || continue
      n="$(basename "$f")"
      echo "local:vztmpl/$n    118.00MB"
    done ;;
  *) exit 0 ;;
esac
MOCK

cat > "$BIN/pvesh" <<'MOCK'
#!/usr/bin/env bash
if [[ "${1:-} ${2:-}" == "get /cluster/nextid" ]]; then
  cat "${MOCK_STATE_DIR:?}/nextid" 2>/dev/null || echo '"109"'
fi
exit 0
MOCK

cat > "$BIN/curl" <<'MOCK'
#!/usr/bin/env bash
printf 'curl %s\n' "$*" >> "${MOCK_STATE_DIR:?}/curl.log"
if [[ -f "${MOCK_STATE_DIR:?}/http_fail" ]]; then
  exit 22
fi
if [[ "$*" == *"%{http_code}"* ]]; then
  printf '200'
fi
exit 0
MOCK

cat > "$BIN/dpkg" <<'MOCK'
#!/usr/bin/env bash
[[ "${1:-}" == "--print-architecture" ]] && echo "amd64"
exit 0
MOCK

cat > "$BIN/sleep" <<'MOCK'
#!/usr/bin/env bash
exit 0
MOCK

chmod +x "$BIN"/*

# Eigene Skripte direkt im Harness testen (kein Root nötig: require_root überspringen).
sed 's/^require_root() {$/require_root() { return 0  # HARNESS-MOCK/' "$INSTALLER" > "$WORK_DIR/installer-under-test.sh"
UNDER_TEST="$WORK_DIR/installer-under-test.sh"
bash -n "$UNDER_TEST" || { echo "✘ Installer-Syntaxfehler"; exit 1; }
CODE="$(cat "$UNDER_TEST")"

export PATH="$BIN:$PATH"

# ── 1. Hilfe & Argumente ────────────────────────────────────────────────────
echo "→ Hilfe & Argumente"
reset_state
run_case "help" 0 bash "$UNDER_TEST" --help
expect_contains "help zeigt Optionen" "--non-interactive"
expect_contains "help nennt Repo" "HatchetMan111/WeltAtlasServer"

run_case "unbekannte Option" 1 bash "$UNDER_TEST" --gibtwirklichnicht
expect_contains "Fehlermeldung unbekannte Option" "Unbekannte Option"

run_case "fehlender Wert" 1 bash "$UNDER_TEST" --port
expect_contains "Wert-Hinweis" "benötigt einen Wert"

run_case "ungültiger Port" 1 env PORT=80 bash "$UNDER_TEST" --non-interactive
expect_contains "Port-Validierung" "Ungültiger Port"

# ── 2. Frischer Install: Host wie ProxSmartHome (Thin-Pool zu voll → local) ──
echo "→ Frischer Install (host, Thin-Pool zu voll → local)"
reset_state
run_case "install non-interactive" 0 env CTID=109 CT_PASSWORD=testpass MOCK_PVESM=host bash "$UNDER_TEST" --non-interactive
expect_contains "Storage-Fallback auf local" "Storage automatisch gewählt: local"
expect_contains "URL in Summary" "http://10.120.1.77:8794/"
expect_contains "Beispiel-Link" "http://10.120.1.77:8794/de/country/AU"
expect_contains "Erfolgsmeldung" "WeltAtlas wurde erfolgreich installiert."
expect_contains "Summary Update-Kommando" "-- --update"
expect_contains "Summary Status-Kommando" "-- --status"
expect_contains "Summary Uninstall-Kommando" "-- --uninstall --yes"
expect_contains "Summary zeigt echte RAW_URL" "raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh"
expect_contains "Root-PW wird angezeigt" "testpass"
CREATE_ARGS="$(cat "$STATE/create-109.args" 2>/dev/null || true)"
if [[ "$CREATE_ARGS" == *"--hostname weltatlas"* && "$CREATE_ARGS" == *"--cores 2"* && "$CREATE_ARGS" == *"--memory 2048"* && "$CREATE_ARGS" == *"--rootfs local:8"* && "$CREATE_ARGS" == *"--unprivileged 1"* && "$CREATE_ARGS" == *"--features nesting=1,keyctl=1"* && "$CREATE_ARGS" == *"--onboot 1"* && "$CREATE_ARGS" == *"ip=dhcp"* ]]; then
  pass "pct create: hostname/cores/memory/rootfs/unprivileged/features/onboot/net"
else
  fail "pct create Argumente" "$CREATE_ARGS"
fi
expect_file_contains "onboot explizit gesetzt" "$STATE/set.log" "set 109 --onboot 1"
expect_file_contains "Template amd64 (13 bevorzugt)" "$STATE/calls.log" "debian-13-standard_13.6-1_amd64.tar.zst"
expect_not_contains "kein arm64-Template" "arm64"
if [[ -f "$STATE/inner-109.sh" ]]; then
  pass "Inner-Script wurde an den CT übergeben"
else
  fail "Inner-Script fehlt"
fi
if [[ "$(cat "$STATE/inner-109.syntax" 2>/dev/null)" == "syntax-ok" ]]; then
  pass "Inner-Script syntaktisch gültig (bash -n)"
else
  fail "Inner-Script Syntaxfehler" "$(cat "$STATE/inner-109.syntax.err" 2>/dev/null)"
fi
INNER="$(cat "$STATE/inner-109.sh" 2>/dev/null || true)"
for needle in "npm ci" "npm run build" "python3 -m venv .venv" "pip install" "useradd --system" "systemctl daemon-reload" "systemctl restart" '${APP_SLUG}.service' "timedatectl set-timezone" "setup_22.x" "reset --hard FETCH_HEAD"; do
  if [[ "$INNER" == *"$needle"* ]]; then pass "Inner-Script enthält: $needle"; else fail "Inner-Script fehlt: $needle"; fi
done
expect_file_contains "curl prüft /health" "$STATE/curl.log" "http://10.120.1.77:8794/health"
expect_file_contains "curl prüft /de/" "$STATE/curl.log" "http://10.120.1.77:8794/de/"

reset_state
run_case "frischer Install ohne CTID (Auto-ID 109)" 0 env CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive
expect_contains "Auto-ID 109 verwendet" "CTID      : 109"
expect_file_contains "Auto-ID: CT angelegt" "$STATE/create-109.args" "--hostname weltatlas"

# ── 3. Storage-Varianten ────────────────────────────────────────────────────
echo "→ Storage-Varianten"
reset_state
run_case "install mit freiem Thin-Pool" 0 env CTID=109 CT_PASSWORD=testpass MOCK_PVESM=thin bash "$UNDER_TEST" --non-interactive
expect_contains "Thin-Pool local-lvm gewählt" "Storage automatisch gewählt: local-lvm"
expect_file_contains "rootfs auf local-lvm" "$STATE/create-109.args" "--rootfs local-lvm:8"

reset_state
run_case "Bytes-Format + inaktive Storage" 0 env CTID=109 CT_PASSWORD=testpass MOCK_PVESM=bytes bash "$UNDER_TEST" --non-interactive
expect_contains "Bytes-KiB-Erkennung: local gewählt" "Storage automatisch gewählt: local"

reset_state
run_case "alle Storages zu voll" 1 env CTID=109 CT_PASSWORD=testpass MOCK_PVESM=full bash "$UNDER_TEST" --non-interactive
expect_contains "Abbruchmeldung Storage" "Kein Storage hat genug freien Platz"
expect_file_missing "kein pct create bei vollem Storage" "$STATE/create-109.args"

reset_state
run_case "expliziter Storage" 0 env CTID=109 CT_PASSWORD=testpass STORAGE=local bash "$UNDER_TEST" --non-interactive
expect_contains "expliziter Storage Hinweis" "explizit vorgegeben"
expect_file_contains "rootfs auf explizitem Storage" "$STATE/create-109.args" "--rootfs local:8"

# ── 4. ID-Kollisionen & One-Liner-Formen ────────────────────────────────────
echo "→ IDs & One-Liner-Formen"
reset_state
: > "$STATE/vm-150"
run_case "ID von VM belegt" 1 env CTID=150 bash "$UNDER_TEST" --non-interactive
expect_contains "VM-Kollisionsmeldung" "bereits von einer VM belegt"
expect_file_missing "kein pct create bei VM-Kollision" "$STATE/create-150.args"

reset_state
run_case "install mit statischer IP + Gateway" 0 env CTID=109 CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive --ip 10.120.1.60/24 --gateway 10.120.1.1
expect_file_contains "net0 mit ip und gw" "$STATE/create-109.args" "name=eth0,bridge=vmbr0,ip=10.120.1.60/24,gw=10.120.1.1"

reset_state
echo '"150"' > "$STATE/nextid"
run_case "One-Liner mit -- vor Optionen" 0 env CTID=150 CT_PASSWORD=testpass bash -c "$CODE" -- --non-interactive
expect_contains "one-liner (--) installiert" "erfolgreich installiert"

reset_state
run_case "One-Liner ohne Trenner (\$0=--non-interactive)" 0 env CTID=150 CT_PASSWORD=testpass bash -c "$CODE" --non-interactive
expect_contains "one-liner (\$0-Fallback) installiert" "erfolgreich installiert"

reset_state
run_case "One-Liner mit überzähligem Anführungszeichen" 0 env CTID=150 CT_PASSWORD=testpass bash -c "$CODE" -- --non-interactive '"'
expect_contains "Stray-Quote toleriert" "erfolgreich installiert"

reset_state
run_case "One-Liner --id 150 (landet in \$0)" 0 env CT_PASSWORD=testpass bash -c "$CODE" --id 150 --non-interactive
expect_file_contains "ID 150 aus \$0 verwendet" "$STATE/create-150.args" "--hostname weltatlas"

reset_state
run_case "Ungültige CTID" 1 env CTID=abc bash "$UNDER_TEST" --non-interactive
expect_contains "CTID numerisch" "numerisch"

# ── 5. Idempotenz, Update, Force, Status, Uninstall ─────────────────────────
echo "→ Idempotenz / Update / Force / Status / Uninstall"
reset_state
make_existing_ct 109 weltatlas running
run_case "erneuter Lauf auf bestehendem CT → Update" 0 env CTID=109 CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive
expect_contains "Idempotenz: Update statt Neuanlegen" "Update abgeschlossen"
expect_file_missing "kein neuer pct create" "$STATE/create-109.args"
if [[ -f "$STATE/destroy.log" ]]; then fail "kein destroy beim Update" "$(cat "$STATE/destroy.log")"; else pass "kein destroy beim Update"; fi
expect_file_contains "Update baut neu" "$STATE/inner-109.sh" "npm run build"

# Port-Übernahme + Ist-Ressourcen in der Summary (Regression: Update/Status auf
# abweichendem Port; Summary zeigte Soll- statt Ist-Werte aus pct config)
reset_state
make_existing_ct 109 weltatlas running 8899 6 6144
run_case "Update ohne --port übernimmt vorhandenen Port 8899" 0 env bash "$UNDER_TEST" --update
expect_contains "vorhandener Port erkannt" "Vorhandenen Web-Port übernommen: 8899"
expect_contains "Summary-URL mit Port 8899" "http://10.120.1.77:8899/"
expect_file_contains "Health-Check auf Port 8899" "$STATE/curl.log" "http://10.120.1.77:8899/health"
expect_file_contains "Unit-Port bleibt 8899" "$STATE/ct-109.port" "8899"
expect_contains "Summary zeigt echte vCPU/RAM aus pct config" "6 vCPU, 6144 MB RAM, 8G Disk"

reset_state
make_existing_ct 109 weltatlas running 8899
run_case "Update mit explizitem --port 8900 überschreibt" 0 env bash "$UNDER_TEST" --update --port 8900
expect_not_contains "keine Port-Übernahme bei --port" "Vorhandenen Web-Port übernommen"
expect_file_contains "Unit-Port auf 8900 gesetzt" "$STATE/ct-109.port" "8900"
expect_file_contains "Health-Check auf Port 8900" "$STATE/curl.log" "http://10.120.1.77:8900/health"
expect_contains "Summary-URL mit Port 8900" "http://10.120.1.77:8900/"

reset_state
make_existing_ct 109 weltatlas running 8899
run_case "Status erkennt vorhandenen Port 8899" 0 env bash "$UNDER_TEST" --status
expect_contains "Status prüft Port 8899" "http://10.120.1.77:8899/health"
expect_file_contains "Status-Health-Check auf 8899" "$STATE/curl.log" "http://10.120.1.77:8899/health"

reset_state
make_existing_ct 120 anderer running
run_case "Hostname-Suche prüft nur die Namensspalte" 1 env bash "$UNDER_TEST" --status --hostname running
expect_contains "Status-Spalte 'running' zählt nicht als Name" "Kein Container"

# HTTPS über Caddy
reset_state
run_case "install mit --https (interne CA)" 0 env CTID=109 CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive --https
expect_file_contains "HTTPS_MODE=internal an Inner-Script" "$STATE/ct-109.env" "HTTPS_MODE=internal"
expect_file_contains "APP_IP an Inner-Script" "$STATE/ct-109.env" "APP_IP=10.120.1.77"
expect_contains "Summary HTTPS-URL" "https://10.120.1.77/"
expect_contains "Summary Root-CA-Hinweis" "/etc/caddy/root-ca.crt"
expect_file_contains "HTTPS-Healthcheck (curl -k)" "$STATE/curl.log" "https://10.120.1.77/health"
INNER="$(cat "$STATE/inner-109.sh" 2>/dev/null || true)"
if [[ "$INNER" == *"tls internal"* && "$INNER" == *"caddy validate"* && "$INNER" == *"reverse_proxy 127.0.0.1:"* && "$INNER" == *"https.conf"* ]]; then
  pass "Inner-Script enthält Caddy-Konfiguration"
else
  fail "Caddy-Konfiguration fehlt im Inner-Script"
fi
if [[ "$(cat "$STATE/inner-109.syntax" 2>/dev/null)" == "syntax-ok" ]]; then
  pass "Inner-Script (HTTPS) syntaktisch gültig"
else
  fail "Inner-Script Syntaxfehler (HTTPS)" "$(cat "$STATE/inner-109.syntax.err" 2>/dev/null)"
fi

reset_state
run_case "install mit --domain atlas.example.org" 0 env CTID=109 CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive --domain atlas.example.org
expect_file_contains "HTTPS_MODE=domain" "$STATE/ct-109.env" "HTTPS_MODE=domain"
expect_file_contains "HTTPS_DOMAIN gesetzt" "$STATE/ct-109.env" "HTTPS_DOMAIN=atlas.example.org"
expect_contains "Summary Domain-URL" "https://atlas.example.org/"
expect_file_contains "ACME-Healthcheck" "$STATE/curl.log" "https://atlas.example.org/health"
expect_not_contains "keine ACME-Warnung im Erfolgsfall" "antwortet noch nicht"

reset_state
run_case "ungültige --domain" 1 env CTID=109 CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive --domain falsch
expect_contains "Domain-Validierung" "Ungültige Domain"

reset_state
make_existing_ct 109 weltatlas running 8794
set_existing_https 109 internal ""
run_case "Update übernimmt vorhandenes HTTPS (interne CA)" 0 env bash "$UNDER_TEST" --update
expect_contains "HTTPS-Übernahme gemeldet" "Vorhandenes HTTPS übernommen: interne CA"
expect_file_contains "Inner-Script behält HTTPS_MODE=internal" "$STATE/ct-109.env" "HTTPS_MODE=internal"
expect_contains "Summary zeigt HTTPS" "https://10.120.1.77/"

reset_state
make_existing_ct 109 weltatlas running 8794
set_existing_https 109 domain "atlas.example.org"
run_case "Update übernimmt vorhandenes HTTPS (Domain)" 0 env bash "$UNDER_TEST" --update
expect_contains "Domain-Übernahme gemeldet" "Vorhandenes HTTPS übernommen: atlas.example.org"
expect_file_contains "Inner-Script behält HTTPS_MODE=domain" "$STATE/ct-109.env" "HTTPS_MODE=domain"

reset_state
make_existing_ct 109 weltatlas running 8794
set_existing_https 109 internal ""
run_case "Update mit --no-https deaktiviert HTTPS" 0 env bash "$UNDER_TEST" --update --no-https
expect_file_contains "Inner-Script HTTPS_MODE=off" "$STATE/ct-109.env" "HTTPS_MODE=off"
expect_not_contains "Summary ohne HTTPS-Zeile" "HTTPS     :"

reset_state
make_existing_ct 109 weltatlas running 8794
set_existing_https 109 internal ""
run_case "Status zeigt vorhandenes HTTPS" 0 env bash "$UNDER_TEST" --status
expect_contains "Status HTTPS-Zeile" "HTTPS     : https://10.120.1.77/ (Caddy, interne CA)"

reset_state
make_existing_ct 109 weltatlas running
run_case "Update über One-Liner (CT per Hostname gefunden)" 0 env bash -c "$CODE" -- --update
expect_contains "Update per Hostname gefunden" "automatisch gefunden"
expect_contains "Update ok" "Update abgeschlossen"

reset_state
make_existing_ct 109 weltatlas stopped
run_case "Update startet gestoppten CT" 0 env bash "$UNDER_TEST" --update
expect_file_contains "gestoppter CT wurde gestartet" "$STATE/calls.log" "pct start 109"
expect_contains "Update nach Start ok" "Update abgeschlossen"

reset_state
make_existing_ct 109 weltatlas running
run_case "Status (aktiv)" 0 env bash "$UNDER_TEST" --status
expect_contains "Status Service" "Service   : active (weltatlas)"
expect_contains "Status IP" "IP        : 10.120.1.77"
expect_contains "Status HTTP" "HTTP      : 200"
expect_contains "Status Build" "Build     :"

reset_state
make_existing_ct 109 weltatlas running
: > "$STATE/service_inactive"
run_case "Status (Service inaktiv → Exit 1)" 1 env bash "$UNDER_TEST" --status
expect_contains "inaktiver Service gemeldet" "Service   : inactive (weltatlas)"

reset_state
make_existing_ct 109 weltatlas running
run_case "Uninstall ohne --yes (non-interactive)" 1 env bash "$UNDER_TEST" --uninstall --non-interactive
expect_contains "Uninstall verlangt --yes" "benötigt --yes"
if [[ -f "$STATE/ct-109.name" ]]; then pass "CT nach abgelehntem Uninstall noch da"; else fail "CT wurde fälschlich gelöscht"; fi

reset_state
make_existing_ct 109 weltatlas running
run_case "Uninstall mit --yes" 0 env bash "$UNDER_TEST" --uninstall --yes
expect_file_contains "destroy --purge aufgerufen" "$STATE/destroy.log" "destroy 109 --purge"
expect_file_missing "CT nach Uninstall weg" "$STATE/ct-109.name"

reset_state
make_existing_ct 109 weltatlas running
run_case "--force löscht und legt neu an" 0 env CTID=109 CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive --force
expect_file_contains "force: destroy aufgerufen" "$STATE/destroy.log" "destroy 109 --purge"
if [[ -f "$STATE/create-109.args" && "$(cat "$STATE/create-109.args")" == *"--hostname weltatlas"* ]]; then
  pass "force: neuer Container angelegt"
else
  fail "force: kein neuer Container"
fi

# ── 6. Fehlerkette ──────────────────────────────────────────────────────────
echo "→ Fehlerkette"
reset_state
: > "$STATE/create_fail"
run_case "pct create schlägt fehl → Exit 1 + Fehlerkette" 1 env CTID=109 CT_PASSWORD=testpass bash "$UNDER_TEST" --non-interactive
expect_contains "Fehlerkette: Phase" "Phase     : Container-Erstellung"
expect_contains "Fehlerkette: Exit-Code" "Exit-Code : 1"
expect_contains "Fehlerkette: Befehl" "Befehl    : pct create"

reset_state
run_case "ohne existierenden CT: --status" 1 env bash "$UNDER_TEST" --status
expect_contains "Status ohne CT: klare Meldung" "Kein Container"

# ── Ergebnis ────────────────────────────────────────────────────────────────
echo
echo "=============================================="
echo "  Harness: ${PASS} grün, ${FAIL} rot"
echo "=============================================="
[[ "$FAIL" -eq 0 ]]
