#!/usr/bin/env bash
# =============================================================================
#  🌍 WeltAtlas – Proxmox VE One-Liner Installer (Community-Scripts-Stil)
#  Repo:   https://github.com/HatchetMan111/WeltAtlasServer
#  Zweck:  Erstellt einen unprivilegierten LXC-Container (Debian 13), baut und
#          installiert WeltAtlas (FastAPI + React/Vite + SQLite-Cache) als
#          systemd-Service und verifiziert Health + UI.
#
#  Aufruf (auf dem Proxmox-Host, als root):
#    bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)"
#
#  Mit Optionen (hinter dem schließenden Anführungszeichen):
#    ... " --id 109 --cores 2 --memory 2048 --rootfs 8 --port 8794
#    ... " --update | --status | --uninstall --yes | --non-interactive | --debug
#    ... " --https | --domain atlas.example.org | --no-https
#
#  Nicht-interaktiv (Automation):
#    CTID=109 CPU=2 RAM=2048 DISK=8 CT_PASSWORD=geheim \
#      bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --non-interactive
# =============================================================================
set -Eeuo pipefail

# ── App-Konfiguration ───────────────────────────────────────────────────────
APP_NAME="WeltAtlas"
APP_SLUG="weltatlas"
# Port aus Umgebung oder Option explizit vorgegeben? Sonst übernehmen --update
# und --status den tatsächlich im Container installierten Port.
PORT_EXPLICIT=0
if [[ -n "${PORT:-}" || -n "${APP_PORT:-}" ]]; then PORT_EXPLICIT=1; fi
APP_PORT="${PORT:-${APP_PORT:-8794}}"

# HTTPS über Caddy: "" = nicht gesetzt (Neuanlage aus, Update übernimmt Bestand),
# "internal" = interne CA (--https), "domain" = ACME (--domain NAME), "off" = aus (--no-https).
HTTPS_MODE=""
HTTPS_DOMAIN="${HTTPS_DOMAIN:-}"
HTTPS_EXPLICIT=0
if [[ -n "${HTTPS_DOMAIN}" ]]; then HTTPS_MODE="domain"; HTTPS_EXPLICIT=1; fi
REPO_OWNER="HatchetMan111"
REPO_NAME="WeltAtlasServer"
REPO_BRANCH="main"
REPO_URL="https://github.com/${REPO_OWNER}/${REPO_NAME}"
RAW_URL="https://raw.githubusercontent.com/${REPO_OWNER}/${REPO_NAME}/${REPO_BRANCH}/install/${APP_SLUG}.sh"
INSTALL_DIR="/opt/${APP_SLUG}"
DATA_DIR="/var/lib/${APP_SLUG}"
SERVICE_NAME="${APP_SLUG}"
HEALTH_PATH="/health"
ONE_LINER='bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)"'

# ── Defaults (per Umgebungsvariable / Option überschreibbar) ────────────────
CT_ID="${CTID:-${CT_ID:-}}"
CT_HOSTNAME="${HOSTNAME_CT:-${CT_HOSTNAME:-$APP_SLUG}}"
CT_STORAGE="${STORAGE:-${CT_STORAGE:-}}"
CT_ROOTFS="${DISK:-${CT_ROOTFS:-8}}"          # GB – Python-venv + Node-Build + Cache
CT_CORES="${CPU:-${CT_CORES:-2}}"             # vCPU – Build + Uvicorn
CT_MEMORY="${RAM:-${CT_MEMORY:-2048}}"        # MB
CT_SWAP="${SWAP:-${CT_SWAP:-1024}}"           # MB
CT_BRIDGE="${BRIDGE:-${CT_BRIDGE:-vmbr0}}"
CT_IP="${STATIC_IP:-${IP:-dhcp}}"             # dhcp oder z. B. 10.120.1.50/24
CT_GATEWAY="${GATEWAY:-${CT_GATEWAY:-}}"
CT_PASSWORD="${CT_PASSWORD:-}"
CT_UNPRIV="${UNPRIV:-1}"
TZ_NAME="${TZ:-${TZ_NAME:-Europe/Berlin}}"
TEMPLATE_STORAGE="${TEMPLATE_STORAGE:-local}"

FORCE_RECREATE=0
NON_INTERACTIVE=0
ASSUME_YES=0
ACTION="install"
CURRENT_STAGE="Initialisierung"
TEMPLATE_VOLID=""
CT_IP_RESOLVED=""
LOG_FILE="/tmp/${APP_SLUG}-install-$(date +%Y%m%d-%H%M%S).log"
TMP_LIST=$(mktemp)

# ── Ausgabe & Logging ──────────────────────────────────────────────────────
if [[ -t 1 ]]; then
  GN=$'\033[1;32m'; YW=$'\033[1;33m'; RD=$'\033[1;31m'
  BL=$'\033[1;34m'; CL=$'\033[0m'
else
  GN=""; YW=""; RD=""; BL=""; CL=""
fi
msg_info() { printf '%s[INFO]%s %s\n' "$BL" "$CL" "$*"; }
msg_ok()   { printf '%s[ OK ]%s %s\n' "$GN" "$CL" "$*"; }
msg_warn() { printf '%s[WARN]%s %s\n' "$YW" "$CL" "$*"; }
msg_err()  { printf '%s[FAIL]%s %s\n' "$RD" "$CL" "$*" >&2; }

# Vollständiges Log mitschreiben (Debugging), Ausgabe bleibt farbig auf stdout.
mkdir -p "$(dirname "$LOG_FILE")" 2>/dev/null || true
if [[ "${WELTATLAS_NO_LOG:-0}" != "1" ]]; then
  exec > >(tee -a "$LOG_FILE") 2>&1
fi

cleanup() {
  rm -f "${TMP_LIST:-}" 2>/dev/null || true
  # Puffer des tee-Hintergrundjobs leeren, damit die Summary nicht verloren geht.
  sleep 0.2 2>/dev/null || true
}
trap cleanup EXIT

on_error() {
  local exit_code=$1 line=$2 cmd=$3
  {
    printf '\n==================== FEHLER ====================\n'
    printf 'Exit-Code : %s\n' "$exit_code"
    printf 'Zeile     : %s\n' "$line"
    printf 'Befehl    : %s\n' "$cmd"
    printf 'Phase     : %s\n' "$CURRENT_STAGE"
    printf 'CTID      : %s\n' "${CT_ID:-<noch nicht gesetzt>}"
    printf 'Logdatei  : %s\n' "$LOG_FILE"
    printf '================================================\n'
  } >&2
  if [[ -n "${CT_ID:-}" ]] && pct status "$CT_ID" &>/dev/null; then
    {
      printf -- '---- Diagnose CT %s ----\n' "$CT_ID"
      pct exec "$CT_ID" -- systemctl status "$SERVICE_NAME" --no-pager -l 2>&1 | tail -n 30 || true
      printf -- '---- journalctl -u %s (letzte 60 Zeilen) ----\n' "$SERVICE_NAME"
      pct exec "$CT_ID" -- journalctl -u "$SERVICE_NAME" -n 60 --no-pager 2>&1 || true
      printf -- '---- Ports ----\n'
      pct exec "$CT_ID" -- ss -ltnp 2>&1 | tail -n 15 || true
    } >&2
  fi
  if [[ -f "$LOG_FILE" ]]; then
    msg_info "Letzte Logzeilen (${LOG_FILE}):"
    tail -n 25 "$LOG_FILE" | sed 's/^/    /' >&2 || true
  fi
  msg_err "Für vollständigen Trace erneut mit --debug starten."
}
trap 'on_error "$?" "$LINENO" "$BASH_COMMAND"' ERR

usage() {
  cat <<EOF
${APP_NAME}-Installer für Proxmox VE – ${REPO_URL}

  ${ONE_LINER} [Optionen]

Optionen:
  --update            Vorhandene Installation aktualisieren (Code neu bauen, Daten bleiben)
  --status            Zustand der bestehenden Installation anzeigen
  --uninstall         Container stoppen und löschen (mit --yes ohne Rückfrage)
  --id ID             Container-ID (Default: nächste freie ID von Proxmox)
  --hostname NAME     Container-Hostname (Default: ${APP_SLUG})
  --cores N           vCPU-Kerne (Default: ${CT_CORES})
  --memory MB         RAM in MB (Default: ${CT_MEMORY})
  --rootfs GB         Disk in GB (Default: ${CT_ROOTFS})
  --storage NAME      Ziel-Storage für die Disk (Default: automatisch, Thin-Pool mit Reserve)
  --bridge NAME       Netzwerk-Bridge (Default: ${CT_BRIDGE})
  --ip CIDR           Statische IP inkl. Prefix, z. B. 10.120.1.60/24 (Default: DHCP)
  --gateway IP        Gateway für die statische IP
  --port PORT         Web-Port (Default: ${APP_PORT})
  --https             HTTPS über Caddy mit interner CA (Port 443, Root-CA wird im CT abgelegt)
  --domain NAME       HTTPS über Caddy mit ACME-Zertifikat für NAME (DNS + Port 80/443 nötig)
  --no-https          HTTPS-Reverse-Proxy entfernen/deaktivieren
  --tz ZEITZONE       Zeitzone im Container (Default: ${TZ_NAME})
  --password PW       Root-Passwort des Containers (leer = generieren, wird angezeigt)
  --unprivileged      Unprivilegierter Container (Default)
  --privileged        Privilegierter Container (nicht empfohlen)
  --force             Vorhandenen Container gleichen Namens/ID löschen und neu anlegen
  --yes, -y           Rückfragen automatisch mit ja beantworten
  --non-interactive   Keine Rückfragen; Defaults + Umgebungsvariablen
  --debug             Bash-Trace (set -x)
  -h, --help          Diese Hilfe

Umgebungsvariablen: CTID CPU RAM DISK STORAGE TEMPLATE_STORAGE BRIDGE
                    STATIC_IP GATEWAY CT_PASSWORD UNPRIV PORT TZ HTTPS_DOMAIN
EOF
}

need_val() { # <option> <restliche-argumente>
  if (( $2 < 2 )); then
    msg_err "Option $1 benötigt einen Wert."
    exit 1
  fi
}

# ── Argumente (bash -c "$(wget …)" -- --update → $0="--", $1="--update";
#             ohne Trenner → $0="--update", $1=…; Copy-Paste-Quotes tolerieren) ─
parse_args() {
  if [[ "${0:-}" == -* && "${0:-}" != "--" ]]; then
    set -- "$0" "$@"
  fi
  local -a norm=()
  local a
  for a in "$@"; do
    case "$a" in
      ""|"--"|"\""|"'") continue ;;
      --*=*) norm+=("${a%%=*}" "${a#*=}") ;;
      *) norm+=("$a") ;;
    esac
  done
  set -- ${norm[@]+"${norm[@]}"}
  while (($#)); do
    case "$1" in
      --update)           ACTION="update"; shift ;;
      --status)           ACTION="status"; shift ;;
      --uninstall)        ACTION="uninstall"; shift ;;
      --id|--ctid)        need_val "$1" "$#"; CT_ID="$2"; shift 2 ;;
      --hostname)         need_val "$1" "$#"; CT_HOSTNAME="$2"; shift 2 ;;
      --storage)          need_val "$1" "$#"; CT_STORAGE="$2"; shift 2 ;;
      --rootfs|--disk)    need_val "$1" "$#"; CT_ROOTFS="$2"; shift 2 ;;
      --cores|--cpu)      need_val "$1" "$#"; CT_CORES="$2"; shift 2 ;;
      --memory|--ram)     need_val "$1" "$#"; CT_MEMORY="$2"; shift 2 ;;
      --swap)             need_val "$1" "$#"; CT_SWAP="$2"; shift 2 ;;
      --bridge)           need_val "$1" "$#"; CT_BRIDGE="$2"; shift 2 ;;
      --ip)               need_val "$1" "$#"; CT_IP="$2"; shift 2 ;;
      --gateway)          need_val "$1" "$#"; CT_GATEWAY="$2"; shift 2 ;;
      --port)             need_val "$1" "$#"; APP_PORT="$2"; PORT_EXPLICIT=1; shift 2 ;;
      --https)            HTTPS_MODE="internal"; HTTPS_EXPLICIT=1; shift ;;
      --domain|--https-domain) need_val "$1" "$#"; HTTPS_MODE="domain"; HTTPS_DOMAIN="$2"; HTTPS_EXPLICIT=1; shift 2 ;;
      --no-https)         HTTPS_MODE="off"; HTTPS_EXPLICIT=1; shift ;;
      --tz)               need_val "$1" "$#"; TZ_NAME="$2"; shift 2 ;;
      --password)         need_val "$1" "$#"; CT_PASSWORD="$2"; shift 2 ;;
      --unprivileged)     CT_UNPRIV=1; shift ;;
      --privileged)       CT_UNPRIV=0; shift ;;
      --force)            FORCE_RECREATE=1; shift ;;
      --yes|-y)           ASSUME_YES=1; shift ;;
      --non-interactive)  NON_INTERACTIVE=1; shift ;;
      --debug|-x)         set -x; shift ;;
      -h|--help)          usage; exit 0 ;;
      *)                  msg_err "Unbekannte Option: $1"; usage >&2; exit 1 ;;
    esac
  done
}

require_root() {
  [[ ${EUID:-$(id -u)} -eq 0 ]] || {
    msg_err "Bitte als root ausführen (Proxmox-Shell oder sudo -i)."
    exit 1
  }
  command -v pct >/dev/null 2>&1 || {
    msg_err "pct nicht gefunden – läuft das auf einem Proxmox-VE-Host?"
    exit 1
  }
}

# ── Interaktion ─────────────────────────────────────────────────────────────
ask() { # <prompt> <default> <zielvariable>
  local prompt=$1 default=$2 __var=$3 answer=""
  if ((NON_INTERACTIVE)) || [[ ! -t 0 ]]; then
    printf -v "$__var" '%s' "$default"
    return
  fi
  if [[ -n "$default" ]]; then
    read -erp "${prompt} [${default}]: " answer
  else
    read -erp "${prompt}: " answer
  fi
  printf -v "$__var" '%s' "${answer:-$default}"
}

ask_yes_no() { # <prompt> <default: y|n>
  local prompt=$1 default=${2:-n} answer=""
  if ((NON_INTERACTIVE)) || [[ ! -t 0 ]]; then
    [[ "$default" == "y" ]]
    return
  fi
  read -r -p "${prompt} [j/N]: " answer
  answer=${answer:-$default}
  [[ "$answer" =~ ^[jJyY]$ ]]
}

# ── Validierung ─────────────────────────────────────────────────────────────
validate_settings() {
  local pair name val
  if ! [[ "$APP_PORT" =~ ^[0-9]+$ ]] || (( APP_PORT < 1024 || APP_PORT > 65535 )); then
    msg_err "Ungültiger Port: '${APP_PORT}' (1024–65535 erwartet; Dienst läuft als non-root)."
    exit 1
  fi
  for pair in "CPU:${CT_CORES}" "RAM:${CT_MEMORY}" "Disk:${CT_ROOTFS}" "Swap:${CT_SWAP}"; do
    name="${pair%%:*}"; val="${pair#*:}"
    if ! [[ "$val" =~ ^[0-9]+$ ]] || (( val < 1 )); then
      msg_err "Ungültiger Wert für ${name}: '${val}' (positive Zahl erwartet)."
      exit 1
    fi
  done
  if [[ "$CT_UNPRIV" != "0" && "$CT_UNPRIV" != "1" ]]; then
    msg_err "UNPRIV muss 0 oder 1 sein."
    exit 1
  fi
  if [[ "$CT_IP" != "dhcp" ]]; then
    if ! [[ "$CT_IP" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]{1,2})$ ]]; then
      msg_err "Statische IP muss als CIDR angegeben werden, z. B. 10.120.1.60/24 (oder 'dhcp')."
      exit 1
    fi
    if [[ -z "$CT_GATEWAY" ]]; then
      msg_warn "Statische IP ohne --gateway – Container hat evtl. kein Default-Routing."
    fi
  fi
  if ! [[ "$CT_HOSTNAME" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?$ ]] || (( ${#CT_HOSTNAME} > 63 )); then
    msg_err "Ungültiger Hostname: '${CT_HOSTNAME}' (klein, a-z0-9 und Bindestriche)."
    exit 1
  fi
  if [[ "$HTTPS_MODE" == "domain" ]]; then
    if [[ -z "$HTTPS_DOMAIN" || ! "$HTTPS_DOMAIN" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ || "$HTTPS_DOMAIN" != *.* || "$HTTPS_DOMAIN" == *..* ]]; then
      msg_err "Ungültige Domain: '${HTTPS_DOMAIN}' (z. B. atlas.example.org erwartet)."
      exit 1
    fi
  fi
}

# ── Storage: Thin-Pools zuerst, aber nur mit Reserve ────────────────────────
select_storage() {
  CURRENT_STAGE="Storage-Auswahl"
  if [[ -n "$CT_STORAGE" ]]; then
    pvesm status --content rootdir 2>/dev/null | awk 'NR>1 {print $1}' > "$TMP_LIST" || true
    if ! grep -qx "$CT_STORAGE" "$TMP_LIST"; then
      msg_err "Storage '${CT_STORAGE}' existiert nicht oder unterstützt kein rootdir."
      exit 1
    fi
    msg_warn "Storage '${CT_STORAGE}' explizit vorgegeben – Platz/Reserve selbst geprüft?"
    return
  fi

  # pvesm status: Name Type Status Total Used Available %.  PVE 9 druckt KiB (Header
  # enthält "KiB"), ältere Versionen Bytes – die Einheit kommt aus dem Header.
  local -a rows=()
  mapfile -t rows < <(pvesm status --content rootdir 2>/dev/null | LC_ALL=C awk '
    NR==1 { kib = ($0 ~ /KiB/) ? 1 : 0; next }
    $3 != "active" { next }
    {
      total = $4
      avail = $(NF-1)
      div = kib ? 1048576 : 1073741824
      printf "%s %s %.1f %.1f\n", $1, $2, total / div, avail / div
    }')

  local thin_pick="" thin_avail="" other_pick="" other_avail="" row name type total_gb avail_gb reserve_gb fits
  for row in "${rows[@]}"; do
    read -r name type total_gb avail_gb <<< "$row"
    case "$type" in
      lvmthin|zfspool|btrfs)
        reserve_gb=$(LC_ALL=C awk -v t="$total_gb" 'BEGIN { r = t + 0; r = r * 0.25; if (r < 5) r = 5; printf "%.1f", r }')
        fits=$(LC_ALL=C awk -v a="$avail_gb" -v d="$CT_ROOTFS" -v r="$reserve_gb" \
          'BEGIN { a += 0; d += 0; r += 0; print (a - d >= r) ? "1" : "0" }')
        if (( fits )) && [[ -z "$thin_pick" ]]; then
          thin_pick="$name"; thin_avail="$avail_gb"
        fi
        ;;
      dir|lvm)
        fits=$(LC_ALL=C awk -v a="$avail_gb" -v d="$CT_ROOTFS" 'BEGIN { a += 0; d += 0; print (a >= d) ? "1" : "0" }')
        if (( fits )) && [[ -z "$other_pick" ]]; then
          other_pick="$name"; other_avail="$avail_gb"
        fi
        ;;
    esac
  done

  if [[ -n "$thin_pick" ]]; then
    CT_STORAGE="$thin_pick"
    msg_info "Storage automatisch gewählt: ${CT_STORAGE} (Thin-Pool, ${thin_avail} GB frei)"
  elif [[ -n "$other_pick" ]]; then
    CT_STORAGE="$other_pick"
    msg_info "Storage automatisch gewählt: ${CT_STORAGE} (${other_avail} GB frei)"
    msg_info "Hinweis: Thin-Pool hatte nicht genug Platz/Reserve – daher ${CT_STORAGE}."
  else
    msg_err "Kein Storage hat genug freien Platz für ${CT_ROOTFS} GB (Thin-Pool zusätzlich mit 25 %/min. 5 GB Reserve)."
    msg_info "pvesm status prüfen, aufräumen, kleineres --rootfs wählen oder STORAGE explizit setzen."
    exit 1
  fi
}

# ── Template ────────────────────────────────────────────────────────────────
select_template() {
  CURRENT_STAGE="Template"
  msg_info "Aktualisiere Template-Liste (pveam update)"
  pveam update >/dev/null 2>&1 || msg_warn "pveam update fehlgeschlagen – nutze vorhandene Liste"

  local arch tpl=""
  arch=$(dpkg --print-architecture 2>/dev/null || echo amd64)
  local ver
  for ver in 13 12; do
    tpl=$(pveam available --section system 2>/dev/null \
      | LC_ALL=C awk -v p="^debian-${ver}-standard_" -v a="_${arch}.tar" \
          '$2 ~ p && index($2, a) {print $2}' \
      | sort -V | tail -n1)
    [[ -n "$tpl" ]] && break
  done
  [[ -n "$tpl" ]] || {
    msg_err "Kein Debian-Template (13 oder 12) für Architektur ${arch} verfügbar."
    exit 1
  }

  local tpl_storage="${TEMPLATE_STORAGE:-local}"
  msg_info "Lade Template ${tpl} nach ${tpl_storage}"
  pveam download "$tpl_storage" "$tpl" >/dev/null 2>&1 || true

  TEMPLATE_VOLID=$(pveam list "$tpl_storage" 2>/dev/null | LC_ALL=C awk -v b="$tpl" '
    {
      line = $0
      sub(/^.*\//, "", line)
      sub(/[[:space:]].*$/, "", line)
      if (line == b) { print $1; exit }
    }') || true
  [[ -n "$TEMPLATE_VOLID" ]] || {
    msg_err "Template ${tpl} wurde nicht in '${tpl_storage}' gefunden (pveam list ${tpl_storage})."
    exit 1
  }
  msg_ok "Template: ${TEMPLATE_VOLID}"
}

# ── Container-ID ────────────────────────────────────────────────────────────
ct_exists() {
  local id=$1
  pct status "$id" &>/dev/null || qm status "$id" &>/dev/null
}

next_free_id() {
  local id
  id=$(pvesh get /cluster/nextid --output-format json 2>/dev/null | tr -dc '0-9' || true)
  [[ "$id" =~ ^[0-9]+$ ]] || id=100
  while ct_exists "$id"; do
    id=$((id + 1))
  done
  printf '%s\n' "$id"
}

validate_ctid() {
  local id=$1
  [[ "$id" =~ ^[0-9]+$ ]] || { msg_err "CTID muss numerisch sein."; return 1; }
  (( id >= 100 && id <= 999999999 )) || { msg_err "CTID muss zwischen 100 und 999999999 liegen."; return 1; }
  # Eine VM mit derselben ID zählt ebenfalls als belegt.
  if pct status "$id" &>/dev/null; then
    msg_err "ID $id ist bereits von einem Container belegt."
    return 1
  fi
  if qm status "$id" &>/dev/null; then
    msg_err "ID $id ist bereits von einer VM belegt."
    return 1
  fi
  return 0
}

find_existing_ctid() {
  local id=""
  # Nur die letzte Spalte (Name) vergleichen – nicht Status/Anzeige-Spalten.
  id=$(pct list 2>/dev/null | LC_ALL=C awk -v n="$CT_HOSTNAME" 'NR > 1 && $NF == n { print $1; exit }') || true
  if [[ -n "$id" ]]; then
    printf '%s\n' "$id"
  fi
  return 0
}

resolve_existing_ctid() {
  if [[ -n "$CT_ID" ]] && pct status "$CT_ID" &>/dev/null; then
    return 0
  fi
  local found=""
  found=$(find_existing_ctid)
  if [[ -n "$found" ]]; then
    CT_ID="$found"
    msg_info "Container ${CT_ID} (${CT_HOSTNAME}) automatisch gefunden"
    return 0
  fi
  if [[ -n "$CT_ID" ]] && qm status "$CT_ID" &>/dev/null; then
    msg_err "ID ${CT_ID} gehört zu einer VM – kein WeltAtlas-Container."
    exit 1
  fi
  msg_err "Kein Container für '${CT_HOSTNAME}' gefunden – CTID=<id> setzen."
  exit 1
}

container_running() {
  local st
  st=$(pct status "$CT_ID" 2>/dev/null) || return 1
  [[ "$st" == *running* ]]
}

# Tatsächlich installierten Web-Port aus der systemd-Unit im Container lesen.
detect_existing_port() {
  local port=""
  port=$(pct exec "$CT_ID" -- cat "/etc/systemd/system/${SERVICE_NAME}.service" 2>/dev/null \
    | sed -n 's/^Environment=.*WELTATLAS_PORT=\([0-9][0-9]*\).*/\1/p' | head -n1 || true)
  if [[ -z "$port" ]]; then
    port=$(pct exec "$CT_ID" -- systemctl show -p Environment "$SERVICE_NAME" 2>/dev/null \
      | sed -n 's/.*WELTATLAS_PORT=\([0-9][0-9]*\).*/\1/p' | head -n1 || true)
  fi
  printf '%s\n' "$port"
}

# Bei --update/--status ohne explizite Port-Angabe den vorhandenen Port
# übernehmen, damit eine Installation mit --port 8899 nicht plötzlich auf 8794
# umgestellt oder dort geprüft wird.
adopt_existing_port() {
  if (( PORT_EXPLICIT )); then return 0; fi
  local p=""
  p=$(detect_existing_port)
  if [[ "$p" =~ ^[0-9]+$ ]] && (( p >= 1024 && p <= 65535 )) && [[ "$p" != "$APP_PORT" ]]; then
    msg_info "Vorhandenen Web-Port übernommen: ${p} (mit --port überschreibbar)"
    APP_PORT="$p"
  fi
}

detect_existing_https() {
  local conf="" mode="" domain=""
  conf=$(pct exec "$CT_ID" -- cat "/etc/${APP_SLUG}/https.conf" 2>/dev/null || true)
  mode=$(printf '%s\n' "$conf" | sed -n 's/^mode=//p' | head -n1)
  domain=$(printf '%s\n' "$conf" | sed -n 's/^domain=//p' | head -n1)
  printf '%s\n%s\n' "$mode" "$domain"
}

# Bei --update/--status ohne HTTPS-Option die vorhandene Caddy-Konfiguration übernehmen.
adopt_existing_https() {
  if (( HTTPS_EXPLICIT )); then return 0; fi
  local info mode domain
  info=$(detect_existing_https)
  mode=$(printf '%s\n' "$info" | sed -n '1p')
  domain=$(printf '%s\n' "$info" | sed -n '2p')
  case "$mode" in
    internal)
      HTTPS_MODE="internal"
      msg_info "Vorhandenes HTTPS übernommen: interne CA (mit --no-https abschaltbar)"
      ;;
    domain)
      if [[ -n "$domain" ]]; then
        HTTPS_MODE="domain"
        HTTPS_DOMAIN="$domain"
        msg_info "Vorhandenes HTTPS übernommen: ${domain} (mit --no-https abschaltbar)"
      fi
      ;;
    *) : ;;
  esac
}

# ── Container-Erstellung ────────────────────────────────────────────────────
create_container() {
  CURRENT_STAGE="Container-Erstellung"
  local net="name=eth0,bridge=${CT_BRIDGE}"
  if [[ "$CT_IP" != "dhcp" ]]; then
    net+=",ip=${CT_IP}"
    [[ -n "$CT_GATEWAY" ]] && net+=",gw=${CT_GATEWAY}"
  else
    net+=",ip=dhcp"
  fi

  local -a args=(
    "$CT_ID" "$TEMPLATE_VOLID"
    --hostname "$CT_HOSTNAME"
    --cores "$CT_CORES"
    --memory "$CT_MEMORY"
    --swap "$CT_SWAP"
    --rootfs "${CT_STORAGE}:${CT_ROOTFS}"
    --net0 "$net"
    --unprivileged "$CT_UNPRIV"
    --features "nesting=1,keyctl=1"
    --onboot 1
    --start 1
    --description "${APP_SLUG} - ${REPO_URL}"
  )
  [[ -n "$CT_PASSWORD" ]] && args+=(--password "$CT_PASSWORD")

  msg_info "Erstelle Container ${CT_ID}: ${CT_CORES} vCPU, ${CT_MEMORY} MB RAM, ${CT_ROOTFS} GB Disk, ${CT_STORAGE}"
  pct create "${args[@]}"
  # PVE 9 setzt onboot nicht zuverlässig aus --onboot → explizit setzen und prüfen.
  pct set "$CT_ID" --onboot 1 >/dev/null
  local ob=""
  ob=$(pct config "$CT_ID" 2>/dev/null | awk -F': ' '/^onboot/ {print $2; exit}' || true)
  if [[ "$ob" != "1" ]]; then
    msg_warn "onboot steht auf '${ob:-?}' – setze erneut"
    pct set "$CT_ID" --onboot 1 >/dev/null
  fi
  msg_ok "Container ${CT_ID} erstellt und gestartet"
}

wait_for_container() {
  CURRENT_STAGE="Container-Start"
  local i ip
  for ((i = 1; i <= 60; i++)); do
    container_running && break
    sleep 1
  done
  if ! container_running; then
    msg_err "Container ${CT_ID} läuft nach 60 s nicht."
    exit 1
  fi
  for ((i = 1; i <= 90; i++)); do
    ip=$(pct exec "$CT_ID" -- ip -4 -o addr show dev eth0 2>/dev/null \
      | awk '{print $4}' | cut -d/ -f1 | head -n1 || true)
    [[ -n "$ip" ]] && break
    sleep 1
  done
  if [[ -z "$ip" ]]; then
    msg_err "Container ${CT_ID} hat keine IPv4-Adresse erhalten."
    pct exec "$CT_ID" -- ip addr || true
    exit 1
  fi
  CT_IP_RESOLVED="$ip"
  msg_ok "Container-IP: ${CT_IP_RESOLVED}"
}

# ── App-Installation im Container (auch für --update) ───────────────────────
run_inner_install() {
  CURRENT_STAGE="${1:-App-Installation}"
  local https_mode="${HTTPS_MODE:-off}"
  [[ "$https_mode" == "off" || -z "$https_mode" ]] && https_mode="off"
  pct exec "$CT_ID" -- env \
    APP_PORT="$APP_PORT" \
    APP_IP="$CT_IP_RESOLVED" \
    HTTPS_MODE="$https_mode" \
    HTTPS_DOMAIN="${HTTPS_DOMAIN:-}" \
    REPO_URL="$REPO_URL" \
    REPO_REF="$REPO_BRANCH" \
    INSTALL_DIR="$INSTALL_DIR" \
    DATA_DIR="$DATA_DIR" \
    APP_SLUG="$APP_SLUG" \
    TZ_NAME="$TZ_NAME" \
    bash -s <<'INNER'
set -Eeuo pipefail
export DEBIAN_FRONTEND=noninteractive
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

apt_retry() {
  local attempt
  for attempt in 1 2 3 4 5; do
    if "$@"; then return 0; fi
    echo "apt-Versuch ${attempt} fehlgeschlagen (Lock?) – warte 10 s" >&2
    sleep 10
  done
  return 1
}

echo "[CT] Pakete installieren (Debian)"
apt_retry apt-get update -qq -o Acquire::Retries=3
apt_retry apt-get install -y -qq --no-install-recommends \
  ca-certificates curl git build-essential python3 python3-venv python3-pip \
  gnupg xz-utils iproute2 systemd-timesyncd
apt-get check >/dev/null
timedatectl set-timezone "$TZ_NAME" 2>/dev/null || true

# Node.js 22 für den Vite-Build (nur wenn nicht passend vorhanden)
node_ok=0
if command -v node >/dev/null 2>&1; then
  node_version=$(node -v 2>/dev/null || true)
  case "$node_version" in
    v22.*|v23.*|v24.*|v25.*|v26.*) node_ok=1 ;;
  esac
fi
if [[ "$node_ok" != "1" ]]; then
  echo "[CT] Node.js 22 einrichten (NodeSource)"
  curl -fsSL --retry 3 --retry-delay 2 https://deb.nodesource.com/setup_22.x -o /tmp/nodesource_setup.sh
  bash /tmp/nodesource_setup.sh
  rm -f /tmp/nodesource_setup.sh
  apt_retry apt-get install -y -qq nodejs
fi
echo "[CT] Node $(node -v), npm $(npm -v)"

# App-Code holen bzw. aktualisieren (Daten liegen außerhalb: /var/lib/weltatlas)
git config --global --add safe.directory "$INSTALL_DIR" 2>/dev/null || true
if [[ -d "$INSTALL_DIR/.git" ]]; then
  echo "[CT] Aktualisiere Quellcode aus ${REPO_URL} (${REPO_REF})"
  git -C "$INSTALL_DIR" fetch --depth 1 origin "$REPO_REF"
  git -C "$INSTALL_DIR" reset --hard FETCH_HEAD
else
  echo "[CT] Klone ${REPO_URL} (${REPO_REF})"
  mkdir -p "$(dirname "$INSTALL_DIR")"
  git clone --depth 1 --branch "$REPO_REF" "$REPO_URL" "$INSTALL_DIR"
fi
BUILD_ID=$(git -C "$INSTALL_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)
printf '%s\n' "$BUILD_ID" > "$INSTALL_DIR/.build-id"

echo "[CT] Baue Frontend (npm ci && npm run build)"
cd "$INSTALL_DIR/app/frontend"
npm ci --no-audit --no-fund --loglevel=error
npm run build
test -f "$INSTALL_DIR/app/frontend/dist/index.html"
test -f "$INSTALL_DIR/app/frontend/dist/sw.js"

echo "[CT] Richte Python-venv ein"
cd "$INSTALL_DIR"
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet --disable-pip-version-check -r "$INSTALL_DIR/app/backend/requirements.txt"
.venv/bin/python -c "import fastapi, uvicorn, httpx" 2>/dev/null || {
  echo "[CT] FEHLER: Python-Abhängigkeiten nicht importierbar" >&2
  exit 1
}

# Dienstbenutzer + Datenverzeichnis (Daten bleiben bei --update erhalten)
if ! id -u "$APP_SLUG" >/dev/null 2>&1; then
  useradd --system --home-dir "$INSTALL_DIR" --shell /usr/sbin/nologin "$APP_SLUG"
fi
mkdir -p "$DATA_DIR"
chown -R "${APP_SLUG}:${APP_SLUG}" "$INSTALL_DIR" "$DATA_DIR"
chmod 750 "$DATA_DIR"

echo "[CT] Installiere systemd-Unit ${APP_SLUG}.service"
install -m 0644 "$INSTALL_DIR/deploy/${APP_SLUG}.service" "/etc/systemd/system/${APP_SLUG}.service"
sed -i "s|__PORT__|${APP_PORT}|g; s|__BUILD__|${BUILD_ID}|g" "/etc/systemd/system/${APP_SLUG}.service"
systemctl daemon-reload
systemctl enable "$APP_SLUG" >/dev/null
systemctl restart "$APP_SLUG"

# Optionaler HTTPS-Reverse-Proxy (Caddy): interne CA oder ACME für eine Domain
if [[ "${HTTPS_MODE:-off}" == "internal" || "${HTTPS_MODE:-off}" == "domain" ]]; then
  if ! command -v caddy >/dev/null 2>&1; then
    echo "[CT] Installiere Caddy"
    apt_retry apt-get install -y -qq --no-install-recommends caddy
  fi
  mkdir -p "/etc/${APP_SLUG}"
  if [[ "$HTTPS_MODE" == "domain" ]]; then
    cat > /etc/caddy/Caddyfile <<CADDY
# generated by ${APP_SLUG} installer (re-run --update to refresh)
{
	admin off
}
${HTTPS_DOMAIN} {
	encode zstd gzip
	reverse_proxy 127.0.0.1:${APP_PORT}
}
CADDY
  else
    if [[ -z "${APP_IP:-}" ]]; then
      echo "[CT] WARN: APP_IP fehlt – Caddy bekommt keine IP-Adresse, nutze :443" >&2
    fi
    cat > /etc/caddy/Caddyfile <<CADDY
# generated by ${APP_SLUG} installer (re-run --update to refresh)
{
	admin off
}
https://${APP_IP:-localhost} {
	tls internal
	encode zstd gzip
	reverse_proxy 127.0.0.1:${APP_PORT}
}
CADDY
  fi
  printf 'mode=%s\ndomain=%s\n' "$HTTPS_MODE" "${HTTPS_DOMAIN:-}" > "/etc/${APP_SLUG}/https.conf"
  chmod 644 "/etc/${APP_SLUG}/https.conf"
  caddy validate --config /etc/caddy/Caddyfile >/dev/null
  systemctl enable caddy >/dev/null
  systemctl restart caddy
  if [[ "$HTTPS_MODE" == "internal" ]]; then
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      ca="/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt"
      if [[ -f "$ca" ]]; then
        cp "$ca" /etc/caddy/root-ca.crt
        chmod 644 /etc/caddy/root-ca.crt
        break
      fi
      sleep 1
    done
  fi
  echo "[CT] Caddy aktiv (${HTTPS_MODE})"
else
  if [[ -f "/etc/${APP_SLUG}/https.conf" ]]; then
    echo "[CT] Entferne HTTPS-Konfiguration"
    rm -f "/etc/${APP_SLUG}/https.conf"
    if [[ -f /etc/caddy/Caddyfile ]] && grep -q "generated by ${APP_SLUG} installer" /etc/caddy/Caddyfile; then
      rm -f /etc/caddy/Caddyfile
    fi
    if command -v caddy >/dev/null 2>&1; then
      systemctl disable --now caddy >/dev/null 2>&1 || true
    fi
  fi
fi
echo "[CT] Fertig (Build ${BUILD_ID})"
INNER
}

install_app() {
  CURRENT_STAGE="App-Installation"
  msg_info "Installiere WeltAtlas im Container (Pakete, Node 22, Build, venv, Service)"
  run_inner_install "App-Installation"
  msg_ok "App-Installation abgeschlossen"
}

update_script() {
  CURRENT_STAGE="Update"
  resolve_existing_ctid
  if ! container_running; then
    msg_info "Starte gestoppten Container ${CT_ID}"
    pct start "$CT_ID"
  fi
  wait_for_container
  adopt_existing_port
  adopt_existing_https
  msg_info "Aktualisiere ${APP_NAME} aus ${REPO_URL} (${REPO_BRANCH}) – Daten in ${DATA_DIR} bleiben erhalten"
  run_inner_install "Update"
  verify
  msg_ok "Update abgeschlossen."
}

# ── Verifikation ────────────────────────────────────────────────────────────
verify() {
  CURRENT_STAGE="Verifikation"
  local ok=1 i active=0 http_ok=0 ui_ok=0

  for ((i = 1; i <= 30; i++)); do
    if pct exec "$CT_ID" -- systemctl is-active --quiet "$SERVICE_NAME" 2>/dev/null; then
      active=1
      break
    fi
    sleep 2
  done
  if (( active )); then
    msg_ok "Service ${SERVICE_NAME} ist aktiv"
  else
    msg_err "Service ${SERVICE_NAME} ist NICHT aktiv"
    ok=0
  fi

  for ((i = 1; i <= 45; i++)); do
    if curl -fsSL --max-time 10 "http://${CT_IP_RESOLVED}:${APP_PORT}${HEALTH_PATH}" >/dev/null 2>&1; then
      http_ok=1
      break
    fi
    sleep 2
  done
  if (( http_ok )); then
    msg_ok "Health-Check antwortet: http://${CT_IP_RESOLVED}:${APP_PORT}${HEALTH_PATH}"
  else
    msg_err "Health-Check antwortet nach 90 s nicht auf Port ${APP_PORT}"
    ok=0
  fi

  for ((i = 1; i <= 15; i++)); do
    if curl -fsSL --max-time 10 "http://${CT_IP_RESOLVED}:${APP_PORT}/de/" >/dev/null 2>&1; then
      ui_ok=1
      break
    fi
    sleep 2
  done
  if (( ui_ok )); then
    msg_ok "Web-UI antwortet: http://${CT_IP_RESOLVED}:${APP_PORT}/de/"
  else
    msg_err "Web-UI (/) antwortet nach 30 s nicht auf Port ${APP_PORT}"
    ok=0
  fi

  if [[ "$HTTPS_MODE" == "internal" ]]; then
    local https_ok=0
    for ((i = 1; i <= 20; i++)); do
      if curl -fsSk --max-time 10 "https://${CT_IP_RESOLVED}${HEALTH_PATH}" >/dev/null 2>&1; then
        https_ok=1
        break
      fi
      sleep 2
    done
    if (( https_ok )); then
      msg_ok "HTTPS antwortet (interne CA): https://${CT_IP_RESOLVED}${HEALTH_PATH}"
    else
      msg_err "HTTPS (Caddy, interne CA) antwortet nach 40 s nicht auf Port 443"
      ok=0
    fi
  elif [[ "$HTTPS_MODE" == "domain" ]]; then
    local https_ok=0
    for ((i = 1; i <= 20; i++)); do
      if curl -fsS --max-time 12 "https://${HTTPS_DOMAIN}${HEALTH_PATH}" >/dev/null 2>&1; then
        https_ok=1
        break
      fi
      sleep 2
    done
    if (( https_ok )); then
      msg_ok "HTTPS antwortet (ACME): https://${HTTPS_DOMAIN}${HEALTH_PATH}"
    else
      msg_warn "HTTPS für ${HTTPS_DOMAIN} antwortet noch nicht – DNS sowie Port 80/443 prüfen; Caddy holt das Zertifikat automatisch nach."
    fi
  fi

  if (( ! ok )); then
    msg_info "---- Diagnose ----"
    pct exec "$CT_ID" -- systemctl status "$SERVICE_NAME" --no-pager -l || true
    pct exec "$CT_ID" -- journalctl -u "$SERVICE_NAME" -n 100 --no-pager || true
    pct exec "$CT_ID" -- ss -ltnp 2>/dev/null || true
    msg_err "Installation unvollständig – siehe Ausgabe oben."
    exit 1
  fi
}

summary() {
  printf '\n'
  msg_ok "${APP_NAME} wurde erfolgreich installiert."
  printf '  URL       : %shttp://%s:%s/%s\n' "$GN" "${CT_IP_RESOLVED:-<CT-IP>}" "$APP_PORT" "$CL"
  printf '  Beispiel  : %shttp://%s:%s/de/country/AU%s\n' "$GN" "${CT_IP_RESOLVED:-<CT-IP>}" "$APP_PORT" "$CL"
  if [[ "$HTTPS_MODE" == "domain" ]]; then
    printf '  HTTPS     : %shttps://%s/%s (Caddy, automatisches ACME-Zertifikat)\n' "$GN" "$HTTPS_DOMAIN" "$CL"
  elif [[ "$HTTPS_MODE" == "internal" ]]; then
    printf '  HTTPS     : %shttps://%s/%s (Caddy, interne CA)\n' "$GN" "${CT_IP_RESOLVED:-<CT-IP>}" "$CL"
    printf '  Root-CA   : /etc/caddy/root-ca.crt im CT – auf Geräten als Zertifizierungsstelle installieren\n'
    printf '              pct exec %s -- cat /etc/caddy/root-ca.crt > weltatlas-ca.crt\n' "$CT_ID"
  fi
  local cfg hostname_actual cores memory rootfs storage_info disk_info build_id
  cfg=$(pct config "$CT_ID" 2>/dev/null || true)
  hostname_actual=$(printf '%s\n' "$cfg" | LC_ALL=C awk -F': ' '/^hostname/ {print $2; exit}')
  cores=$(printf '%s\n' "$cfg" | LC_ALL=C awk -F': ' '/^cores/ {print $2; exit}')
  memory=$(printf '%s\n' "$cfg" | LC_ALL=C awk -F': ' '/^memory/ {print $2; exit}')
  [[ -n "$cores" ]] || cores="$CT_CORES"
  [[ -n "$memory" ]] || memory="$CT_MEMORY"
  printf '  Hostname  : %s\n' "${hostname_actual:-$CT_HOSTNAME}"
  printf '  CTID      : %s\n' "$CT_ID"
  rootfs=$(printf '%s\n' "$cfg" | LC_ALL=C awk -F': ' '/^rootfs/ {print $2; exit}')
  storage_info="${CT_STORAGE:-}"
  [[ -z "$storage_info" && -n "$rootfs" ]] && storage_info="${rootfs%%:*}"
  disk_info=$(printf '%s\n' "$rootfs" | sed -n 's/.*size=\([^,]*\).*/\1/p')
  [[ -n "$disk_info" ]] || disk_info="${CT_ROOTFS}G"
  printf '  Ressourcen: %s vCPU, %s MB RAM, %s Disk' "$cores" "$memory" "$disk_info"
  [[ -n "$storage_info" ]] && printf ' (%s)' "$storage_info"
  printf '\n'
  build_id=$(pct exec "$CT_ID" -- cat "$INSTALL_DIR/.build-id" 2>/dev/null | tr -d '[:space:]' || true)
  [[ -n "$build_id" ]] && printf '  Build     : %s\n' "$build_id"
  printf '  Daten     : %s (SQLite-Cache, bleibt bei --update)\n' "$DATA_DIR"
  printf '  Installer : %s\n' "$RAW_URL"
  if [[ -n "${CT_PASSWORD:-}" ]]; then
    printf '  Root-PW   : %s (wird im Klartext angezeigt – danach ändern!)\n' "$CT_PASSWORD"
  fi
  printf '  Update    : CTID=%s %s -- --update\n' "$CT_ID" "$ONE_LINER"
  printf '  Status    : CTID=%s %s -- --status\n' "$CT_ID" "$ONE_LINER"
  printf '  Entfernen : CTID=%s %s -- --uninstall --yes\n' "$CT_ID" "$ONE_LINER"
  printf '  Konsole   : pct enter %s\n' "$CT_ID"
  printf '  Hinweis   : PWA/Offline braucht HTTPS oder localhost (LAN-HTTP: Manifest/Icons,\n'
  printf '              aber kein Service Worker). Mit --https richtet der Installer Caddy ein.\n'
}

status_script() {
  CURRENT_STAGE="Status"
  resolve_existing_ctid
  local state="stopped" ip="" svc="inactive" http_code="000" build_id=""
  container_running && state="running"
  if [[ "$state" == "running" ]]; then
    adopt_existing_port
    adopt_existing_https
    pct exec "$CT_ID" -- systemctl is-active --quiet "$SERVICE_NAME" 2>/dev/null && svc="active" || true
    ip=$(pct exec "$CT_ID" -- hostname -I 2>/dev/null | tr ' ' '\n' | sed -n '1p') || true
    build_id=$(pct exec "$CT_ID" -- cat "$INSTALL_DIR/.build-id" 2>/dev/null | tr -d '[:space:]' || true)
    if [[ -n "$ip" ]]; then
      http_code=$(curl -sSL -o /dev/null -w '%{http_code}' --max-time 10 \
        "http://${ip}:${APP_PORT}${HEALTH_PATH}" 2>/dev/null || true)
      [[ -n "$http_code" ]] || http_code="000"
    fi
  fi
  printf '  Container : %s (%s)\n' "$CT_ID" "$CT_HOSTNAME"
  printf '  Zustand   : %s\n' "$state"
  printf '  Service   : %s (%s)\n' "$svc" "$SERVICE_NAME"
  printf '  IP        : %s\n' "${ip:-<keine>}"
  printf '  Build     : %s\n' "${build_id:-<unbekannt>}"
  printf '  HTTP      : %s -> http://%s:%s%s\n' "$http_code" "${ip:-<ip>}" "$APP_PORT" "$HEALTH_PATH"
  if [[ "$HTTPS_MODE" == "internal" ]]; then
    printf '  HTTPS     : https://%s/ (Caddy, interne CA)\n' "${ip:-<ip>}"
  elif [[ "$HTTPS_MODE" == "domain" ]]; then
    printf '  HTTPS     : https://%s/ (Caddy, ACME)\n' "$HTTPS_DOMAIN"
  fi
  if [[ "$state" == "running" && "$svc" == "active" ]]; then
    exit 0
  fi
  exit 1
}

uninstall_script() {
  CURRENT_STAGE="Uninstall"
  resolve_existing_ctid
  if (( ! ASSUME_YES )); then
    if (( NON_INTERACTIVE )); then
      msg_err "Uninstall im non-interactive Modus benötigt --yes."
      exit 1
    fi
    if ! ask_yes_no "Container ${CT_ID} (${APP_NAME}) inkl. Daten wirklich löschen?" n; then
      msg_info "Abgebrochen."
      exit 0
    fi
  fi
  if container_running; then
    pct stop "$CT_ID" --timeout 60 >/dev/null 2>&1 || true
  fi
  pct destroy "$CT_ID" --purge >/dev/null 2>&1 || pct destroy "$CT_ID" --purge
  msg_ok "Container ${CT_ID} (${APP_NAME}) entfernt."
}

# Bestehenden Container bei erneutem Installationslauf → Update anbieten statt neu bauen.
handle_existing() {
  if (( FORCE_RECREATE )); then
    msg_warn "--force: vorhandener Container ${CT_ID} wird gelöscht und neu angelegt."
    if container_running; then
      pct stop "$CT_ID" --timeout 60 >/dev/null 2>&1 || true
    fi
    pct destroy "$CT_ID" --purge >/dev/null 2>&1 || pct destroy "$CT_ID" --purge
    return 0
  fi
  msg_warn "Container ${CT_ID} existiert bereits."
  if (( ASSUME_YES )) || (( NON_INTERACTIVE )) || [[ ! -t 0 ]]; then
    msg_info "Idempotent: vorhandene Installation wird aktualisiert (--force = neu anlegen)."
  elif ask_yes_no "Update von ${APP_NAME} in ${CT_ID} durchführen? (Nein = abbrechen)" y; then
    :
  else
    msg_info "Kein Update gewünscht – beende."
    exit 0
  fi
  update_script
  summary
  exit 0
}

# ── Hauptablauf ─────────────────────────────────────────────────────────────
main() {
  parse_args "$@"
  require_root

  case "$ACTION" in
    update)
      resolve_existing_ctid
      validate_settings
      update_script
      summary
      exit 0
      ;;
    status)
      status_script
      exit 0
      ;;
    uninstall)
      uninstall_script
      exit 0
      ;;
  esac

  validate_settings

  # Explizite ID: nicht belegt = neu anlegen; belegt = Update anbieten.
  if [[ -n "$CT_ID" ]]; then
    if ! [[ "$CT_ID" =~ ^[0-9]+$ ]]; then
      msg_err "CTID muss numerisch sein."
      exit 1
    fi
    if qm status "$CT_ID" &>/dev/null; then
      msg_err "ID ${CT_ID} ist bereits von einer VM belegt."
      exit 1
    fi
    if pct status "$CT_ID" &>/dev/null; then
      local keep_id="$CT_ID"
      handle_existing
      # --force: Container gelöscht, ID darf jetzt neu belegt werden.
      CT_ID="$keep_id"
      validate_ctid "$CT_ID" || exit 1
    fi
  else
    existing=$(find_existing_ctid)
    if [[ -n "$existing" ]]; then
      CT_ID="$existing"
      local keep_id="$existing"
      handle_existing
      # --force: alter Container gelöscht; ID ist wieder frei.
      CT_ID="$keep_id"
      validate_ctid "$CT_ID" || exit 1
    else
      CT_ID=$(next_free_id)
    fi
  fi

  # Interaktive Abfragen (Defaults in Klammern) – nur bei neuem Container.
  if (( ! NON_INTERACTIVE )) && [[ -t 0 ]]; then
    local input
    ask "Container-ID" "$CT_ID" input
    while ! validate_ctid "$input"; do
      ask "Container-ID" "$CT_ID" input
    done
    CT_ID="$input"

    ask "CPU-Kerne" "$CT_CORES" CT_CORES
    ask "RAM in MB" "$CT_MEMORY" CT_MEMORY
    ask "Disk in GB" "$CT_ROOTFS" CT_ROOTFS
    if ask_yes_no "Unprivileged Container (empfohlen)?" y; then
      CT_UNPRIV=1
    else
      CT_UNPRIV=0
      msg_warn "Privileged Container: mehr Rechte im Host-Kernel. Nur wenn die App es zwingend braucht."
    fi
    ask "Statische IP (CIDR, leer = DHCP)" "$([[ "$CT_IP" == "dhcp" ]] && echo "" || echo "$CT_IP")" CT_IP
    if [[ -z "$CT_IP" ]]; then
      CT_IP="dhcp"
    else
      ask "Gateway" "$CT_GATEWAY" CT_GATEWAY
    fi
    ask "Root-Passwort für den Container (leer = generieren)" "$CT_PASSWORD" CT_PASSWORD
    validate_settings
  fi
  if [[ -z "$CT_PASSWORD" ]]; then
    CT_PASSWORD=$(openssl rand -base64 12)
  fi

  select_storage
  select_template
  validate_ctid "$CT_ID" || exit 1
  create_container
  wait_for_container
  install_app
  verify
  summary
}

main "$@"
