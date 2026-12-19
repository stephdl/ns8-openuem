*** Settings ***
Library    SSHLibrary

*** Variables ***
${module_id}    ${EMPTY}
${HOST}    openuem.example.org
${ADMIN_PASSWORD}    Robot.Test.Pass1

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

Check if a configuration without host is refused
    ${rc} =    Execute Command
    ...    api-cli run module/${module_id}/configure-module --data '{"admin_password": "${ADMIN_PASSWORD}", "org_name": "Robot", "org_country": "FR"}'
    ...    return_rc=True  return_stdout=False
    Should Not Be Equal As Integers    ${rc}  0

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

Check if an agent enrollment can be created
    ${output} =    Run module action    create-agent-enrollment    {"max_uses": 2}
    &{enrollment} =    Evaluate    json.loads($output)    modules=json
    Should Be Equal As Integers    ${enrollment.max_uses}    2
    Should Start With    ${enrollment.nats_server}    ${HOST}:

Check if the RustDesk server can be turned on
    Run module action    configure-module    {"rustdesk_enabled": true}
    &{config} =    Get configuration
    Should Be True    ${config.rustdesk_enabled}
    Should Not Contain    ${config.rustdesk_key}    +
    Should Not Be Empty    ${config.rustdesk_key}
    ${port} =    Set Variable    ${config.rustdesk_port}
    Wait Until Keyword Succeeds    1 min    5s    RustDesk listens    ${port}
    ${output} =    Run module action    create-agent-enrollment    {"max_uses": 1}
    Should Contain    ${output}    --rustdesk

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
