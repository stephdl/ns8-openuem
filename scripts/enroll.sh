#!/bin/sh

#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Install the OpenUEM agent and enroll it into an NS8 OpenUEM instance.
# Usage, as root: OPENUEM_TOKEN=<token> sh enroll.sh --server <host> --port <port> --ca-sha256 <hex> [--rustdesk]
# The token comes from the Agents page of the module. It works once and expires after 24 hours.
# --ca-sha256 is the SHA-256 of the OpenUEM CA: the script trusts the enrollment port through this CA only.
# --rustdesk installs the RustDesk client: the agent configures it but does not install it.

set -eu

RELEASES=https://github.com/open-uem/openuem-agent/releases/download
# renovate: datasource=github-releases depName=rustdesk/rustdesk
RUSTDESK_VERSION=1.5.5
RUSTDESK_RELEASES=https://github.com/rustdesk/rustdesk/releases/download
CONF=/etc/openuem-agent
GROUP=openuem-agent

die() {
    echo "enroll: $*" >&2
    exit 1
}

fail_curl() {
    case $1 in
        60|51) die "the certificate of $server:$port is not valid for $server or not signed by the OpenUEM CA" ;;
        7|28) die "port $port of $server is not reachable, check the firewall" ;;
        22) die "the token was refused: it expired or was already used, or the server cannot sign the certificate now" ;;
        *) die "$server:$port is not reachable (curl exit code $1)" ;;
    esac
}

# SHA-256 of the DER of a certificate, PEM or DER, without openssl
cert_sha256() {
    if grep -q -- '-----BEGIN' "$1"; then
        sed '/-----/d' "$1" | tr -d '\r\n' | base64 -d | sha256sum | cut -d' ' -f1
    else
        sha256sum "$1" | cut -d' ' -f1
    fi
}

fetch_bundle() {
    rc=0
    # Not trusted yet, so no token is sent here: the thumbprint of the command decides
    curl -fsS --insecure -o "$tmp/ca.cer" "https://$server:$port/ca.cer" || rc=$?
    [ "$rc" -eq 0 ] || fail_curl "$rc"
    [ "$(cert_sha256 "$tmp/ca.cer")" = "$ca_sha256" ] || die "the CA of $server:$port does not match the install command"
    curl -fsS --cacert "$tmp/ca.cer" -o "$1" "https://$server:$port/$OPENUEM_TOKEN" || rc=$?
    [ "$rc" -eq 0 ] || fail_curl "$rc"
}

install_agent() {
    [ -d "$CONF" ] && return 0
    arch=$(uname -m | sed -e 's/x86_64/amd64/' -e 's/aarch64/arm64/')
    if command -v apt-get >/dev/null; then
        curl -fsSLo "$tmp/agent.deb" "$RELEASES/v$version/openuem-agent_${version}_$arch.deb"
        # The package asks for the NATS server in a loop that never ends without an answer.
        # Its default VNC proxy port is 1433, not the 1443 of the Windows installer.
        debconf-set-selections <<EOF
openuem-agent openuem-agent/nats-server string $(cat "$tmp/bundle/server")
openuem-agent openuem-agent/sftp-port string 2022
openuem-agent openuem-agent/vnc-proxy-port string 1443
EOF
        # The postinst of the package calls sudo, missing on a minimal Debian
        if ! command -v sudo >/dev/null; then
            apt-get update
            DEBIAN_FRONTEND=noninteractive apt-get install -y sudo
        fi
        DEBIAN_FRONTEND=noninteractive apt-get install -y "$tmp/agent.deb"
    elif command -v dnf >/dev/null; then
        # The package needs hwinfo, x11vnc and python3-passlib from EPEL on Enterprise Linux
        install_epel
        dnf install -y "$RELEASES/v$version/openuem-agent_${version}_$arch.rpm"
    else
        die "no apt-get or dnf found, install the agent package by hand"
    fi
}

install_epel() {
    # shellcheck disable=SC1091
    if [ "$(. /etc/os-release; echo "$ID")" != fedora ]; then dnf install -y epel-release; fi
}

# The agent looks for /usr/bin/rustdesk and restarts the rustdesk service the package installs
install_rustdesk() {
    [ -x /usr/bin/rustdesk ] && return 0
    arch=$(uname -m)
    if command -v apt-get >/dev/null; then
        curl -fsSLo "$tmp/rustdesk.deb" "$RUSTDESK_RELEASES/$RUSTDESK_VERSION/rustdesk-$RUSTDESK_VERSION-$arch.deb"
        DEBIAN_FRONTEND=noninteractive apt-get install -y "$tmp/rustdesk.deb"
    elif command -v dnf >/dev/null; then
        # libxdo comes from EPEL on Enterprise Linux
        install_epel
        dnf install -y "$RUSTDESK_RELEASES/$RUSTDESK_VERSION/rustdesk-$RUSTDESK_VERSION-0.$arch.rpm"
    else
        die "no apt-get or dnf found, install RustDesk by hand"
    fi
}

# Set key in [section] of the agent ini. With --default, keep a value already there.
set_ini() {
    ini=$CONF/openuem.ini
    touch "$ini"
    if [ "$1" = --default ]; then
        shift
        grep -q "^$2 *= *[^ ]" "$ini" && return 0
    fi
    grep -q "^\[$1\]" "$ini" || printf '\n[%s]\n' "$1" >> "$ini"
    if grep -q "^$2 *=" "$ini"; then
        sed -i "s|^$2 *=.*|$2 = $3|" "$ini"
    else
        sed -i "s|^\[$1\]\$|[$1]\n$2 = $3|" "$ini"
    fi
}

# The admin browser opens the VNC proxy directly and the console opens SFTP: both must pass the firewall
open_firewall() {
    if command -v firewall-cmd >/dev/null && firewall-cmd -q --state 2>/dev/null; then
        for port in "$@"; do firewall-cmd -q --permanent --add-port="$port/tcp"; done
        firewall-cmd -q --reload
    elif command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q '^Status: active'; then
        for port in "$@"; do ufw allow "$port/tcp" >/dev/null; done
    fi
}

main() {
    server='' port='' ca_sha256='' rustdesk=''
    while [ $# -gt 0 ]; do
        case $1 in
            --server) server=${2:-}; shift 2 ;;
            --port) port=${2:-}; shift 2 ;;
            --ca-sha256) ca_sha256=$(printf '%s' "${2:-}" | tr 'A-F' 'a-f'); shift 2 ;;
            --rustdesk) rustdesk=1; shift ;;
            *) die "unknown option $1" ;;
        esac
    done
    [ "$(id -u)" -eq 0 ] || die "run as root"
    [ -n "$server" ] || die "--server is required"
    [ -n "$port" ] || die "--port is required"
    [ -n "$ca_sha256" ] || die "--ca-sha256 is required"
    [ -n "${OPENUEM_TOKEN:-}" ] || die "OPENUEM_TOKEN is not set"

    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    fetch_bundle "$tmp/bundle.tgz"
    mkdir "$tmp/bundle"
    tar -xzf "$tmp/bundle.tgz" -C "$tmp/bundle"
    version=$(cat "$tmp/bundle/version")

    install_agent
    [ -z "$rustdesk" ] || install_rustdesk
    # The units run with Group=openuem-agent but the RPM does not create it: systemd then refuses to start
    getent group "$GROUP" >/dev/null || groupadd -r "$GROUP"

    install -d -m 0700 "$CONF/certificates"
    for f in ca.cer sftp.cer agent.cer agent.key; do
        install -m 0600 "$tmp/bundle/$f" "$CONF/certificates/$f"
    done
    set_ini NATS NATSServers "$(cat "$tmp/bundle/server")"
    # Same ports as the Windows installer. The Linux package leaves them empty: no VNC proxy and no SFTP
    set_ini --default Agent VNCProxyPort 1443
    set_ini --default Agent SFTPPort 2022
    chgrp -R "$GROUP" "$CONF"
    open_firewall "$(sed -n 's/^VNCProxyPort *= *//p' "$CONF/openuem.ini")" "$(sed -n 's/^SFTPPort *= *//p' "$CONF/openuem.ini")"

    systemctl enable openuem-agent openuem-agent-updater
    systemctl restart openuem-agent openuem-agent-updater
    sleep 3
    systemctl -q is-active openuem-agent || die "openuem-agent did not start, see: journalctl -u openuem-agent"
    echo "OpenUEM agent enrolled into $(cat "$tmp/bundle/server")"
}

# Called last: a truncated download runs nothing
main "$@"
