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
    Wait Until Keyword Succeeds    5 min    10s    Get computer
    [Arguments]    ${hostname}
    ${output} =    Run module action    list-computers
    &{computer} =    Evaluate    next(filter(lambda c, h=$hostname: c['hostname'] == h, json.loads($output)['computers']))    modules=json
    RETURN    ${computer}

Console answers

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

Check if openuem is removed correctly
    ${rc} =    Execute Command    remove-module --no-preserve ${module_id}
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
