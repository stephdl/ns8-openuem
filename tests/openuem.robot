*** Settings ***
Library    SSHLibrary

*** Variables ***
${module_id}    ${EMPTY}
${HOST}    openuem.example.org
${ADMIN_PASSWORD}    Robot.Test.Pass1
${CLUSTER_USER}    admin
${CLUSTER_PASSWORD}    Nethesis,1234

*** Keywords ***
Run module action
    [Arguments]    ${action}    ${data}={}
    ${output}  ${rc} =    Execute Command
    ...    api-cli run module/${module_id}/${action} --data '${data}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    RETURN    ${output}

Get configuration
    ${output} =    Run module action    get-configuration
    &{config} =    Evaluate    json.loads($output)    modules=json
    RETURN    ${config}

Run task
    [Arguments]    ${action}    ${data}={}
    ${output}  ${rc} =    Execute Command
    ...    api-cli run ${action} --data '${data}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    ${response} =    Evaluate    json.loads($output)    modules=json
    RETURN    ${response}

Configure fails with
    [Documentation]    An empty ${error} checks the exit code only.
    [Arguments]    ${data}    ${error}=${EMPTY}    ${target}=${module_id}
    ${output}  ${rc} =    Execute Command
    ...    api-cli run module/${target}/configure-module --data '${data}'
    ...    return_rc=True
    Should Not Be Equal As Integers    ${rc}  0    ${output}
    IF    $error
        Should Contain    ${output}    ${error}
    END

Configuration is unchanged
    [Arguments]    ${before}
    &{config} =    Get configuration
    Should Be Equal    ${config.host}    ${before.host}
    Should Be Equal    ${config.org_name}    ${before.org_name}
    Should Be Equal    ${config.nats_port}    ${before.nats_port}

Module env
    [Arguments]    ${name}
    ${value} =    Execute Command    runagent -m ${module_id} printenv ${name}
    Should Not Be Empty    ${value}
    RETURN    ${value.strip()}

Dex discovery answers
    ${output}  ${rc} =    Execute Command
    ...    curl -kfsS --resolve ${HOST}:443:127.0.0.1 https://${HOST}/dex/.well-known/openid-configuration
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    &{discovery} =    Evaluate    json.loads($output)    modules=json
    Should Be Equal    ${discovery.issuer}    https://${HOST}/dex

Remove the other instance
    ${other} =    Get Variable Value    ${other_id}
    IF    $other
        Execute Command    remove-module --no-preserve ${other}
    END

Remove the test backup
    ${bid} =    Get Variable Value    ${backup_id}
    IF    $bid
        Execute Command    api-cli run cluster/remove-backup --data '{"id":${bid}}'
    END
    ${created} =    Get Variable Value    ${repository_created}    ${FALSE}
    IF    ${created}
        Execute Command    api-cli run cluster/remove-backup-repository --data '{"id":"${repository}"}'
    END

Get computer
    [Arguments]    ${hostname}
    ${output} =    Run module action    list-computers
    &{computer} =    Evaluate    next(filter(lambda c, h=$hostname: c['hostname'] == h, json.loads($output)['computers']))    modules=json
    RETURN    ${computer}

Console answers
    ${rc} =    Execute Command
    ...    curl -kfsS -o /dev/null --resolve ${HOST}:443:127.0.0.1 https://${HOST}/
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0

Database answers
    &{config} =    Get configuration
    Should Be True    ${config.running}

Create install commands
    [Arguments]    ${hostname}
    ${output} =    Run module action    add-computer    {"hostname": "${hostname}"}
    &{enrollment} =    Evaluate    json.loads($output)    modules=json
    ${token} =    Evaluate    re.search(r"OPENUEM_TOKEN='([^']+)'", $enrollment['shell']).group(1)    modules=re
    ${port} =    Evaluate    re.search(r"--port '?([0-9]+)", $enrollment['shell']).group(1)    modules=re
    ${thumb} =    Evaluate    re.search(r"--ca-sha256 '?([0-9A-Fa-f]{64})", $enrollment['shell']).group(1).lower()    modules=re
    RETURN    ${enrollment}    ${token}    ${port}    ${thumb}

Fetch the CA
    [Documentation]    Download ca.cer from the enrollment port without trust, like the scripts do,
    ...                and return the SHA-256 of its DER.
    [Arguments]    ${port}    ${host}=${HOST}
    ${rc} =    Execute Command
    ...    curl -fsSk -o /tmp/enroll-ca.cer --resolve ${host}:${port}:127.0.0.1 https://${host}:${port}/ca.cer
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${thumb} =    Execute Command
    ...    f=/tmp/enroll-ca.cer; if grep -q BEGIN $f; then sed '/-----/d' $f | base64 -d; else cat $f; fi | sha256sum | cut -d' ' -f1
    RETURN    ${thumb}

Enroll on the TLS port
    [Documentation]    Trade the token for the bundle, trusting the OpenUEM CA only. Return the HTTP code.
    [Arguments]    ${token}    ${port}    ${host}=${HOST}
    ${code} =    Execute Command
    ...    curl -sS --cacert /tmp/enroll-ca.cer -o /tmp/bundle.tgz -w '\%{http_code}' --resolve ${host}:${port}:127.0.0.1 https://${host}:${port}/${token}
    RETURN    ${code}

Served certificate
    [Documentation]    The certificate the enrollment port presents, in PEM.
    [Arguments]    ${port}    ${host}=${HOST}
    ${rc} =    Execute Command
    ...    openssl s_client -connect 127.0.0.1:${port} -servername ${host} </dev/null 2>/dev/null | openssl x509 > /tmp/enroll-server.cer
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0

Served fingerprint
    [Arguments]    ${port}    ${host}=${HOST}
    Served certificate    ${port}    ${host}
    ${fingerprint} =    Execute Command    openssl x509 -in /tmp/enroll-server.cer -noout -fingerprint -sha256
    Should Not Be Empty    ${fingerprint}
    RETURN    ${fingerprint}

Served certificate names
    [Arguments]    ${port}    ${host}
    Served certificate    ${port}    ${host}
    ${san} =    Execute Command    openssl x509 -in /tmp/enroll-server.cer -noout -ext subjectAltName
    Should Contain    ${san}    DNS:${host}

RustDesk listens
    [Arguments]    ${port}
    ${rc} =    Execute Command    ss -Hltn 'sport = :${port}' | grep -q .
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${rc} =    Execute Command    ss -Hlun 'sport = :${port}' | grep -q .
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0

Login to cluster-admin
    New Page    https://${NODE_ADDR}/cluster-admin/
    Fill Text    text="Username"    ${CLUSTER_USER}
    Click    button >> text="Continue"
    Fill Text    text="Password"    ${CLUSTER_PASSWORD}
    Click    button >> text="Log in"
    Wait For Elements State    css=#main-content    visible    timeout=10s

Take a page screenshot
    [Arguments]    ${page}    ${title}    ${filename}
    Go To    https://${NODE_ADDR}/cluster-admin/#/apps/${module_id}${page}
    Wait For Elements State    iframe >>> h2 >> text="${title}"    visible    timeout=10s
    # The page fills itself from several tasks: let them land
    Sleep    5s
    Take Screenshot    filename=${OUTPUT DIR}/browser/screenshot/${filename}.png

*** Test Cases ***
Check if openuem is installed correctly
    ${output}  ${rc} =    Execute Command    add-module ${IMAGE_URL} 1
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    &{output} =    Evaluate    ${output}
    Set Global Variable    ${module_id}    ${output.module_id}

Check if the default configuration is empty
    &{config} =    Get configuration
    Should Be Equal    ${config.host}    ${EMPTY}
    Should Not Be True    ${config.admin_password_set}
    Should Not Be True    ${config.certs_locked}
    Should Be True    "smarthost_host" in $config
    Should Be True    "smarthost_port" in $config
    ${port_type} =    Evaluate    type($config["smarthost_port"]).__name__
    Should Be Equal    ${port_type}    int

Check if a configuration without host is refused
    ${rc} =    Execute Command
    ...    api-cli run module/${module_id}/configure-module --data '{"admin_password": "${ADMIN_PASSWORD}", "org_name": "Robot", "org_country": "FR"}'
    ...    return_rc=True  return_stdout=False
    Should Not Be Equal As Integers    ${rc}  0

Check if the first configuration needs an admin password
    Configure fails with
    ...    {"host": "${HOST}", "lets_encrypt": false, "org_name": "Robot", "org_country": "FR"}
    ...    admin_password_required
    &{config} =    Get configuration
    Should Be Equal    ${config.host}    ${EMPTY}
    Should Not Be True    ${config.admin_password_set}

Take screenshots of the first setup
    [Documentation]    The instance is not configured yet. Tagged ui: the shared runner
    ...                skips it unless RUN_UI_TESTS is true, since it needs a browser.
    [Tags]    ui
    Import Library    Browser
    New Browser    chromium    headless=True
    New Context    ignoreHTTPSErrors=True    viewport={'width': 1280, 'height': 900}
    Login to cluster-admin
    Take a page screenshot    ?page=settings    Settings    0._First_setup
    Close Browser

Check if openuem can be configured
    Run module action    configure-module
    ...    {"host": "${HOST}", "lets_encrypt": false, "admin_password": "${ADMIN_PASSWORD}", "org_name": "Robot", "org_country": "FR"}
    &{config} =    Get configuration
    Should Be Equal    ${config.host}    ${HOST}
    Should Be True    ${config.admin_password_set}
    Should Be Equal    ${config.org_name}    Robot

Check if openuem works as expected
    Wait Until Keyword Succeeds    5 min    10s    Database answers
    Wait Until Keyword Succeeds    5 min    10s    Console answers

Check if the Dex discovery answers through Traefik
    Wait Until Keyword Succeeds    2 min    10s    Dex discovery answers

Check if a weak admin password is refused
    &{before} =    Get configuration
    # No quote, backtick, $ or ! here: the data goes through single quotes in the shell
    Configure fails with    {"admin_password": "Short.1a"}    password_length
    Configure fails with    {"admin_password": "Robot Test Pass1."}    password_characters
    Configure fails with    {"admin_password": "robot.test.pass1"}    password_classes
    Configuration is unchanged    ${before}

Check if a wrong organization is refused
    &{before} =    Get configuration
    Configure fails with    {"org_name": "${SPACE * 3}"}    org_name_required
    Configure fails with    {"org_name": "Robot, Inc"}    forbidden_characters
    # The input schema refuses it, with no error name of our own
    Configure fails with    {"org_country": "fr"}
    Configuration is unchanged    ${before}
    &{config} =    Get configuration
    Should Be Equal    ${config.org_country}    FR

Check if a NATS port in the allocator range is refused
    &{before} =    Get configuration
    Configure fails with    {"nats_port": 30000}    port_in_allocator_range
    Configuration is unchanged    ${before}

Check if a NATS port in the RustDesk block is refused
    &{before} =    Get configuration
    # The block of base port 15001 is 15000 to 15004
    Configure fails with    {"nats_port": 15000, "rustdesk_enabled": true, "rustdesk_port": 15001}    port_in_rustdesk_block
    Configuration is unchanged    ${before}
    &{config} =    Get configuration
    Should Not Be True    ${config.rustdesk_enabled}

Check if a NATS port in use is refused
    &{before} =    Get configuration
    ${enroll} =    Module env    ENROLL_PORT
    # Any TCP listener of the node below the allocator range, except our own ports
    ${port} =    Execute Command
    ...    ss -Htln | awk -v nats=${before.nats_port} -v enroll=${enroll} '{n = split($4, a, ":"); p = a[n] + 0; if (p >= 1024 && p <= 19999 && p != nats && p != enroll) print p}' | sort -nu | head -n 1
    Should Not Be Empty    ${port}    No TCP port in use between 1024 and 19999 on the node
    Configure fails with    {"nats_port": ${port}}    port_in_use
    Configuration is unchanged    ${before}

Check if a NATS port of another instance is refused
    ${output}  ${rc} =    Execute Command    add-module ${IMAGE_URL} 1
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    &{output} =    Evaluate    ${output}
    Set Suite Variable    ${other_id}    ${output.module_id}
    # Only other OpenUEM instances count: give the unconfigured one a NATS port
    ${output}  ${rc} =    Execute Command    runagent redis-exec HSET module/${other_id}/environment NATS_PORT 4500
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    &{before} =    Get configuration
    Configure fails with    {"nats_port": 4500}    port_used_by_module
    Configuration is unchanged    ${before}

Check if a host routed by Traefik is refused
    [Teardown]    Remove the other instance
    ${other} =    Get Variable Value    ${other_id}
    Should Be True    $other    The other instance was not installed
    # The route of the main instance answers for this host
    Configure fails with
    ...    {"host": "${HOST}", "lets_encrypt": false, "admin_password": "${ADMIN_PASSWORD}", "org_name": "Robot", "org_country": "FR"}
    ...    domain_already_used_in_traefik    ${other}

Check if a computer can be added and enrolled once
    ${enrollment}  ${token}  ${port}  ${thumb} =    Create install commands    pc-robot-01
    Should Start With    ${enrollment.nats_server}    ${HOST}:
    # Both commands carry the same port and CA thumbprint, and no Traefik pin
    ${ps_port} =    Evaluate    re.search(r"-Port '?([0-9]+)", $enrollment['powershell']).group(1)    modules=re
    ${ps_thumb} =    Evaluate    re.search(r"-CaHash '?([0-9A-Fa-f]{64})", $enrollment['powershell']).group(1).lower()    modules=re
    Should Be Equal    ${ps_port}    ${port}
    Should Be Equal    ${ps_thumb}    ${thumb}
    Should Not Contain    ${enrollment.shell}    --pin
    Should Not Contain    ${enrollment.powershell}    -CertHash
    Set Suite Variable    ${enroll_port}    ${port}
    ${served} =    Wait Until Keyword Succeeds    1 min    5s    Fetch the CA    ${port}
    Should Be Equal    ${served}    ${thumb}
    ${code} =    Enroll on the TLS port    ${token}    ${port}
    Should Be Equal    ${code}    200
    ${subject} =    Execute Command    tar -xOzf /tmp/bundle.tgz agent.cer | openssl x509 -noout -subject
    Should Contain    ${subject}    CN=OpenUEM Agent
    # The token works once
    ${code} =    Execute Command    curl -sS --cacert /tmp/enroll-ca.cer -o /dev/null -w '\%{http_code}' --resolve ${HOST}:${port}:127.0.0.1 https://${HOST}:${port}/${token}
    Should Be Equal    ${code}    404
    &{computer} =    Get computer    pc-robot-01
    Should Be Equal    ${computer.state}    enrolled
    Set Suite Variable    ${computer_id}    ${computer.id}

Check if a computer can be revoked
    Run module action    revoke-computer    {"id": "${computer_id}"}
    &{computer} =    Get computer    pc-robot-01
    Should Be Equal    ${computer.state}    revoked
    ${serial} =    Execute Command    tar -xOzf /tmp/bundle.tgz agent.cer | openssl x509 -noout -serial | cut -d= -f2
    ${count} =    Execute Command    runagent -m ${module_id} podman exec postgres-app psql -U openuem -d openuem -Atc "SELECT count(*) FROM revocations WHERE serial = x'${serial}'::bigint"
    Should Be Equal    ${count}    1
    Run module action    remove-computer    {"id": "${computer_id}"}
    Execute Command    rm -f /tmp/bundle.tgz

Check if the Traefik route serves only the CA
    ${rc} =    Execute Command
    ...    curl -fsSk -o /tmp/enroll-traefik-ca.cer --resolve ${HOST}:443:127.0.0.1 https://${HOST}/enroll/ca.cer && cmp -s /tmp/enroll-traefik-ca.cer /tmp/enroll-ca.cer
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${enrollment}  ${token}  ${port}  ${thumb} =    Create install commands    pc-robot-02
    ${code} =    Execute Command    curl -sk -o /dev/null -w '\%{http_code}' --resolve ${HOST}:443:127.0.0.1 https://${HOST}/enroll/${token}
    Should Be Equal    ${code}    404
    # The refused token was not spent
    ${code} =    Enroll on the TLS port    ${token}    ${port}
    Should Be Equal    ${code}    200
    &{computer} =    Get computer    pc-robot-02
    Run module action    remove-computer    {"id": "${computer.id}"}
    Execute Command    rm -f /tmp/bundle.tgz /tmp/enroll-traefik-ca.cer

Check if the enrollment certificate is signed by the CA for the host
    Served certificate    ${enroll_port}
    ${rc} =    Execute Command    openssl verify -CAfile /tmp/enroll-ca.cer /tmp/enroll-server.cer
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    # Exit code 60: the peer certificate cannot be authenticated
    ${rc} =    Execute Command
    ...    curl -sS -o /dev/null --cacert /tmp/enroll-ca.cer --resolve other.example.org:${enroll_port}:127.0.0.1 https://other.example.org:${enroll_port}/ca.cer
    ...    return_rc=True  return_stdout=False  return_stderr=False
    Should Be Equal As Integers    ${rc}  60
    ${rc} =    Execute Command
    ...    curl -sS -o /dev/null --resolve ${HOST}:${enroll_port}:127.0.0.1 https://${HOST}:${enroll_port}/ca.cer
    ...    return_rc=True  return_stdout=False  return_stderr=False
    Should Be Equal As Integers    ${rc}  60
    Execute Command    rm -f /tmp/enroll-server.cer

Check if the enrollment port is open in the firewall
    &{config} =    Get configuration
    ${output} =    Execute Command    firewall-cmd --info-service=${module_id}
    Should Contain    ${output}    ${config.nats_port}/tcp
    Should Contain    ${output}    ${enroll_port}/tcp

Check if the renewal timer keeps a valid enrollment certificate
    ${rc} =    Execute Command    runagent -m ${module_id} systemctl --user -q is-enabled openuem-enroll-renew.timer
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${rc} =    Execute Command    runagent -m ${module_id} systemctl --user -q is-active openuem-enroll-renew.timer
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${before} =    Execute Command    runagent -m ${module_id} systemctl --user show -p MainPID -p ActiveEnterTimestamp openuem-enroll.service
    ${cert_before} =    Served fingerprint    ${enroll_port}
    ${output}  ${rc} =    Execute Command    runagent -m ${module_id} systemctl --user start openuem-enroll-renew.service
    ...    return_rc=True  return_stderr=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0    ${output}
    ${result} =    Execute Command    runagent -m ${module_id} systemctl --user show -p Result --value openuem-enroll-renew.service
    Should Be Equal    ${result}    success
    # The certificate has more than 60 days left: no renewal, no restart
    ${after} =    Execute Command    runagent -m ${module_id} systemctl --user show -p MainPID -p ActiveEnterTimestamp openuem-enroll.service
    Should Be Equal    ${after}    ${before}
    ${cert_after} =    Served fingerprint    ${enroll_port}
    Should Be Equal    ${cert_after}    ${cert_before}
    Execute Command    rm -f /tmp/enroll-server.cer

Check if enroll.sh refuses a wrong CA or host name
    [Teardown]    Execute Command    sed -i '/# robot-enroll$/d' /etc/hosts
    Put File    ${CURDIR}/../scripts/enroll.sh    /tmp/enroll.sh
    # CI has no public name: the script resolves the host through this line
    Execute Command    echo '127.0.0.1 ${HOST} # robot-enroll' >> /etc/hosts
    ${enrollment}  ${token}  ${port}  ${thumb} =    Create install commands    pc-robot-03
    ${bad} =    Evaluate    $thumb[:-1] + ('1' if $thumb[-1] == '0' else '0')
    ${stderr}  ${rc} =    Execute Command
    ...    OPENUEM_TOKEN='${token}' sh /tmp/enroll.sh --server ${HOST} --port ${port} --ca-sha256 ${bad}
    ...    return_rc=True  return_stdout=False  return_stderr=True
    Should Be Equal As Integers    ${rc}  1    ${stderr}
    Should Contain    ${stderr}    does not match
    ${stderr}  ${rc} =    Execute Command
    ...    OPENUEM_TOKEN='${token}' sh /tmp/enroll.sh --server localhost --port ${port} --ca-sha256 ${thumb}
    ...    return_rc=True  return_stdout=False  return_stderr=True
    Should Be Equal As Integers    ${rc}  1    ${stderr}
    Should Contain    ${stderr}    not valid for
    # Both runs stop before any package install
    ${rc} =    Execute Command    test -e /etc/openuem-agent
    ...    return_rc=True  return_stdout=False
    Should Not Be Equal As Integers    ${rc}  0
    &{computer} =    Get computer    pc-robot-03
    Should Be Equal    ${computer.state}    pending
    Run module action    remove-computer    {"id": "${computer.id}"}
    Execute Command    rm -f /tmp/enroll.sh

Check if enrollment survives a Traefik restart
    ${enrollment}  ${token}  ${port}  ${thumb} =    Create install commands    pc-robot-04
    ${rc} =    Execute Command    runagent -m traefik1 systemctl --user restart traefik
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${code} =    Enroll on the TLS port    ${token}    ${port}
    Should Be Equal    ${code}    200
    &{computer} =    Get computer    pc-robot-04
    Should Be Equal    ${computer.state}    enrolled
    Run module action    remove-computer    {"id": "${computer.id}"}
    Execute Command    rm -f /tmp/bundle.tgz

Check if the RustDesk server can be turned on
    Run module action    configure-module    {"rustdesk_enabled": true}
    &{config} =    Get configuration
    Should Be True    ${config.rustdesk_enabled}
    Should Not Contain    ${config.rustdesk_key}    +
    Should Not Be Empty    ${config.rustdesk_key}
    ${port} =    Set Variable    ${config.rustdesk_port}
    Wait Until Keyword Succeeds    1 min    5s    RustDesk listens    ${port}
    ${output} =    Run module action    add-computer    {"hostname": "pc-robot-rustdesk"}
    Should Contain    ${output}    --rustdesk
    &{computer} =    Get computer    pc-robot-rustdesk
    Run module action    remove-computer    {"id": "${computer.id}"}

Take screenshots
    [Documentation]    RustDesk is on and the instance is configured. No Save button is
    ...                clicked: option B has one per section.
    [Tags]    ui
    Import Library    Browser
    New Browser    chromium    headless=True
    New Context    ignoreHTTPSErrors=True    viewport={'width': 1280, 'height': 900}
    Login to cluster-admin
    Take a page screenshot    ${EMPTY}    Status    1._Status
    Take a page screenshot    ?page=agents    Agents    2._Agents
    Take a page screenshot    ?page=settings    Settings    3._Settings
    Close Browser

Check if a partial configure keeps the other values
    Run module action    configure-module    {"mail_from": "robot@${HOST}"}
    &{config} =    Get configuration
    Should Be Equal    ${config.mail_from}    robot@${HOST}
    Should Be Equal    ${config.host}    ${HOST}
    Should Be Equal    ${config.org_name}    Robot
    Should Be True    ${config.rustdesk_enabled}

Check if a RustDesk port in use is refused
    &{config} =    Get configuration
    # The NATS port is inside the block of the base port NATS_PORT + 1
    ${port} =    Evaluate    ${config.nats_port} + 1
    ${output}  ${rc} =    Execute Command
    ...    api-cli run module/${module_id}/configure-module --data '{"rustdesk_enabled": true, "rustdesk_port": ${port}}'
    ...    return_rc=True
    Should Not Be Equal As Integers    ${rc}  0
    Should Contain    ${output}    rustdesk_ports_in_use

Check if the RustDesk server can be turned off
    Run module action    configure-module    {"rustdesk_enabled": false}
    &{config} =    Get configuration
    Should Not Be True    ${config.rustdesk_enabled}
    ${rc} =    Execute Command    runagent -m ${module_id} systemctl --user -q is-active rustdesk-app.service
    ...    return_rc=True  return_stdout=False
    Should Not Be Equal As Integers    ${rc}  0

Check if the enrollment certificate follows a host change
    ${new_host} =    Set Variable    openuem2.example.org
    Run module action    configure-module    {"host": "${new_host}"}
    Wait Until Keyword Succeeds    5 min    10s    Database answers
    ${enrollment}  ${token}  ${port}  ${thumb} =    Create install commands    pc-robot-05
    Wait Until Keyword Succeeds    1 min    5s    Served certificate names    ${port}    ${new_host}
    ${served} =    Fetch the CA    ${port}    ${new_host}
    Should Be Equal    ${served}    ${thumb}
    ${code} =    Enroll on the TLS port    ${token}    ${port}    ${new_host}
    Should Be Equal    ${code}    200
    &{computer} =    Get computer    pc-robot-05
    Run module action    remove-computer    {"id": "${computer.id}"}
    Execute Command    rm -f /tmp/bundle.tgz /tmp/enroll-ca.cer /tmp/enroll-server.cer

Check if openuem can be backed up and restored
    [Teardown]    Remove the test backup
    &{before} =    Get configuration
    ${uuid} =    Module env    MODULE_UUID
    ${node} =    Module env    NODE_ID
    # A repository URL must be unique: reuse the node local one if it exists
    ${ip} =    Execute Command    redis-cli hget node/${node}/vpn ip_address
    ${url} =    Set Variable    webdav:http://${ip.strip()}:4694
    ${repos} =    Run task    cluster/list-backup-repositories
    ${found} =    Evaluate    [r["id"] for r in $repos["repositories"] if r["url"] == $url]
    IF    ${found}
        Set Suite Variable    ${repository}    ${found}[0]
    ELSE
        ${out} =    Run task    cluster/add-backup-repository
        ...    {"provider":"cluster","name":"openuem-test","url":"${url}","password":"","parameters":{}}
        Set Suite Variable    ${repository}    ${out}[id]
        Set Suite Variable    ${repository_created}    ${TRUE}
    END
    # run-backup skips a disabled backup, so enable it on a far schedule
    ${bid} =    Run task    cluster/add-backup
    ...    {"name":"openuem-test","instances":["${module_id}"],"repository":"${repository}","schedule":"*-12-31 03:17:00","retention":1,"enabled":true}
    Set Suite Variable    ${backup_id}    ${bid}
    ${output}  ${rc} =    Execute Command    api-cli run cluster/run-backup --data '{"id":${backup_id}}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    ${snapshots} =    Run task    cluster/read-backup-snapshots
    ...    {"repository":"${repository}","path":"openuem/${uuid}"}
    Should Not Be Empty    ${snapshots}
    ${snapshot} =    Set Variable    ${snapshots}[-1][id]
    # Remove first: with replace, the old instance would still hold the NATS port and the restored one would not start
    ${rc} =    Execute Command    remove-module --no-preserve ${module_id}
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${out} =    Run task    cluster/restore-module
    ...    {"repository":"${repository}","path":"openuem/${uuid}","snapshot":"${snapshot}","node":${node},"replace":false}
    Set Global Variable    ${module_id}    ${out}[module_id]
    &{config} =    Get configuration
    Should Be Equal    ${config.host}    ${before.host}
    Should Be Equal    ${config.org_name}    ${before.org_name}
    Wait Until Keyword Succeeds    5 min    10s    Database answers

Check if openuem is removed correctly
    &{config} =    Get configuration
    # The restore allocated the enrollment port again
    ${enroll} =    Module env    ENROLL_PORT
    ${output} =    Execute Command    firewall-cmd --info-service=${module_id}
    Should Contain    ${output}    ${config.nats_port}/tcp
    Should Contain    ${output}    ${enroll}/tcp
    Set Suite Variable    ${removed_id}    ${module_id}
    Set Suite Variable    ${removed_nats_port}    ${config.nats_port}
    Set Suite Variable    ${removed_enroll_port}    ${enroll}
    ${rc} =    Execute Command    remove-module --no-preserve ${module_id}
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0

Check if the firewall is closed after the removal
    ${rc} =    Execute Command    firewall-cmd --info-service=${removed_id}
    ...    return_rc=True  return_stdout=False  return_stderr=False
    Should Not Be Equal As Integers    ${rc}  0
    ${services} =    Execute Command    firewall-cmd --list-services
    Should Not Contain    ${services}    ${removed_id}
    ${ports} =    Execute Command    firewall-cmd --list-ports
    Should Not Contain    ${ports}    ${removed_nats_port}/tcp
    Should Not Contain    ${ports}    ${removed_enroll_port}/tcp
