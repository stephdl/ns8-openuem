*** Settings ***
Library    SSHLibrary
Library    Collections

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
    Dictionary Should Contain Key    ${config}    smarthost_host
    Dictionary Should Contain Key    ${config}    smarthost_port
    ${port_is_int} =    Evaluate    isinstance($config['smarthost_port'], int)
    Should Be True    ${port_is_int}

Check if a configuration without host is refused
    ${rc} =    Execute Command
    ...    api-cli run module/${module_id}/configure-module --data '{"admin_password": "${ADMIN_PASSWORD}", "org_name": "Robot", "org_country": "FR"}'
    ...    return_rc=True  return_stdout=False
    Should Not Be Equal As Integers    ${rc}  0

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

Check if a computer can be added and enrolled once
    ${output} =    Run module action    add-computer    {"hostname": "pc-robot-01"}
    &{enrollment} =    Evaluate    json.loads($output)    modules=json
    Should Start With    ${enrollment.nats_server}    ${HOST}:
    ${token} =    Evaluate    re.search(r"OPENUEM_TOKEN='([^']+)'", $enrollment['shell']).group(1)    modules=re
    ${code} =    Execute Command    curl -sk -o /tmp/bundle.tgz -w '\%{http_code}' --resolve ${HOST}:443:127.0.0.1 https://${HOST}/enroll/${token}
    Should Be Equal    ${code}    200
    ${subject} =    Execute Command    tar -xOzf /tmp/bundle.tgz agent.cer | openssl x509 -noout -subject
    Should Contain    ${subject}    CN=OpenUEM Agent
    # The token works once
    ${code} =    Execute Command    curl -sk -o /dev/null -w '\%{http_code}' --resolve ${HOST}:443:127.0.0.1 https://${HOST}/enroll/${token}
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

Check if openuem is removed correctly
    ${rc} =    Execute Command    remove-module --no-preserve ${module_id}
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
