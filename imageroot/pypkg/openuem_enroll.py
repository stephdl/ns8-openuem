#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Enrollment commands for the agents. Every agent shares the same certificate and key:
# the commands hold a secret and are shown only on request.

import base64
import io
import os
import tarfile
import openuem_module as om

# renovate: datasource=github-releases depName=open-uem/openuem-agent
AGENT_VERSION = "0.11.0"
RELEASES = "https://github.com/open-uem/openuem-agent/releases/download"
# Source file in state/certificates, name expected by the agent
FILES = {
    "ca.cer": "ca/ca.cer",
    "sftp.cer": "console/sftp.cer",
    "agent.cer": "agents/agent.cer",
    "agent.key": "agents/agent.key",
}


def read_files():
    files = {}
    for name, path in FILES.items():
        with open(os.path.join(om.CERTS_DIR, path), "rb") as f:
            files[name] = f.read()
    return files


def bundle(files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = 0o600 if name.endswith(".key") else 0o644
            tar.addfile(info, io.BytesIO(content))
    return base64.b64encode(raw.getvalue()).decode()


def shell_script(server, files):
    v = AGENT_VERSION
    return f"""set -e
ARCH=$(uname -m | sed -e 's/x86_64/amd64/' -e 's/aarch64/arm64/')
if [ ! -d /etc/openuem-agent ]; then
  if command -v apt-get >/dev/null; then
    curl -fsSLo /tmp/openuem-agent.deb {RELEASES}/v{v}/openuem-agent_{v}_$ARCH.deb
    DEBIAN_FRONTEND=noninteractive apt-get install -y /tmp/openuem-agent.deb
    rm -f /tmp/openuem-agent.deb
  else
    # The package needs hwinfo, x11vnc and python3-passlib from EPEL on Enterprise Linux
    if [ "$(. /etc/os-release; echo "$ID")" != fedora ]; then dnf install -y epel-release; fi
    dnf install -y {RELEASES}/v{v}/openuem-agent_{v}_$ARCH.rpm
  fi
fi
install -d -m 0700 /etc/openuem-agent/certificates
echo '{bundle(files)}' | base64 -d | tar -xz -C /etc/openuem-agent/certificates
INI=/etc/openuem-agent/openuem.ini
touch $INI
grep -q '^\\[NATS\\]' $INI || printf '\\n[NATS]\\n' >> $INI
if grep -q '^NATSServers' $INI; then
  sed -i 's|^NATSServers.*|NATSServers = {server}|' $INI
else
  sed -i 's|^\\[NATS\\]$|[NATS]\\nNATSServers = {server}|' $INI
fi
systemctl enable openuem-agent openuem-agent-updater
systemctl restart openuem-agent openuem-agent-updater
"""


def powershell_script(server, files):
    v = AGENT_VERSION
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$dir = Join-Path $env:TEMP 'openuem-enroll'",
        "New-Item -ItemType Directory -Force -Path $dir | Out-Null",
    ]
    for name, content in files.items():
        b64 = base64.b64encode(content).decode()
        lines.append(f"[IO.File]::WriteAllBytes((Join-Path $dir '{name}'), [Convert]::FromBase64String('{b64}'))")
    lines += [
        f"Invoke-WebRequest -UseBasicParsing -OutFile (Join-Path $dir 'setup.exe') '{RELEASES}/v{v}/openuem-agent_{v}_amd64.exe'",
        "Start-Process -Wait -FilePath (Join-Path $dir 'setup.exe') -ArgumentList @("
        f"'/server={server}', \"/cacert=$dir\\ca.cer\", \"/cert=$dir\\agent.cer\", \"/key=$dir\\agent.key\", "
        "\"/sftpcert=$dir\\sftp.cer\", '/sftp=2022', '/vnc=1443', '/VERYSILENT')",
        "Remove-Item -Recurse -Force $dir",
    ]
    return "\n".join(lines) + "\n"


def enrollment():
    server = f"{os.environ['TRAEFIK_HOST']}:{os.environ['NATS_PORT']}"
    files = read_files()
    return {
        "nats_server": server,
        "agent_version": AGENT_VERSION,
        "shell": shell_script(server, files),
        "powershell": powershell_script(server, files),
    }
