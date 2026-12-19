<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("settings.title") }}</h2>
      </cv-column>
    </cv-row>
    <cv-row v-if="error.getConfiguration">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.get-configuration')"
          :description="error.getConfiguration"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row v-if="!isLoaded && loading.getConfiguration">
      <cv-column>
        <cv-tile light>
          <cv-skeleton-text :paragraph="true" :line-count="8" />
        </cv-tile>
      </cv-column>
    </cv-row>
    <template v-if="isLoaded && !isConfigured">
      <cv-row>
        <cv-column>
          <NsInlineNotification
            kind="info"
            :title="$t('settings.first_setup_title')"
            :description="$t('settings.first_setup_description')"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <cv-form @submit.prevent="saveSection('first')">
              <h4 class="mg-bottom-md">{{ $t("settings.console_title") }}</h4>
              <p class="section-description maxwidth">
                {{ $t("settings.console_description_first") }}
              </p>
              <NsTextInput
                :label="$t('settings.host')"
                placeholder="openuem.example.org"
                v-model.trim="host"
                :helper-text="
                  certsLocked
                    ? $t('settings.host_locked_helper')
                    : $t('settings.host_helper')
                "
                :invalid-message="$t(error.host)"
                :disabled="isBusy('console') || certsLocked"
                class="mg-bottom maxwidth"
                ref="host"
              />
              <NsToggle
                value="letsEncrypt"
                :label="core.$t('apps_lets_encrypt.request_https_certificate')"
                v-model="isLetsEncryptEnabled"
                :disabled="isBusy('console')"
                class="mg-bottom"
              >
                <template #tooltip>
                  <div class="mg-bottom-sm">
                    {{ core.$t("apps_lets_encrypt.lets_encrypt_tips") }}
                  </div>
                  <div class="mg-bottom-sm">
                    <cv-link @click="goToCertificates">
                      {{ core.$t("apps_lets_encrypt.go_to_tls_certificates") }}
                    </cv-link>
                  </div>
                </template>
                <template slot="text-left">{{
                  $t("settings.disabled")
                }}</template>
                <template slot="text-right">{{
                  $t("settings.enabled")
                }}</template>
              </NsToggle>
              <h4 class="mg-top mg-bottom-md">
                {{ $t("settings.admin_title") }}
              </h4>
              <i18n
                path="settings.admin_description"
                tag="p"
                class="section-description maxwidth"
              >
                <template #account><strong>openuem</strong></template>
              </i18n>
              <NsToggle
                v-if="adminPasswordSet"
                key="changeAdminPassword"
                value="changeAdminPassword"
                :label="$t('settings.change_admin_password')"
                v-model="isChangeAdminPassword"
                :disabled="isBusy('admin')"
                class="mg-bottom"
              >
                <template slot="text-left">{{
                  $t("settings.disabled")
                }}</template>
                <template slot="text-right">{{
                  $t("settings.enabled")
                }}</template>
              </NsToggle>
              <NsPasswordInput
                v-if="isAdminPasswordActive"
                key="adminPassword"
                :newPasswordLabel="$t('settings.admin_password')"
                :confirmPasswordLabel="$t('settings.admin_password_confirm')"
                v-model="adminPassword"
                @passwordValidation="onAdminPasswordValidation"
                :newPasswordInvalidMessage="$t(error.admin_password)"
                :confirmPasswordInvalidMessage="
                  $t(error.admin_password_confirm)
                "
                :passwordHideLabel="core.$t('password.hide_password')"
                :passwordShowLabel="core.$t('password.show_password')"
                :lengthLabel="core.$t('password.long_enough')"
                :lowercaseLabel="core.$t('password.lowercase_letter')"
                :uppercaseLabel="core.$t('password.uppercase_letter')"
                :numberLabel="core.$t('password.number')"
                :symbolLabel="core.$t('password.symbol')"
                :equalLabel="core.$t('password.equal')"
                :focus="focusAdminPassword"
                :minLength="12"
                :disabled="isBusy('admin')"
                class="mg-bottom maxwidth"
              />
              <h4 class="mg-top mg-bottom-md">
                {{ $t("settings.certs_title") }}
              </h4>
              <p class="section-description maxwidth">
                {{ $t("settings.certs_description") }}
              </p>
              <NsTextInput
                type="number"
                min="1024"
                max="65535"
                v-model.number="natsPort"
                :label="$t('settings.nats_port')"
                :helper-text="$t('settings.nats_port_helper')"
                :invalid-message="$t(error.nats_port)"
                :disabled="isBusy('certs')"
                class="mg-bottom maxwidth"
                ref="nats_port"
              />
              <NsTextInput
                :label="$t('settings.org_name')"
                v-model.trim="orgName"
                :invalid-message="$t(error.org_name)"
                :disabled="isBusy('certs')"
                class="mg-bottom maxwidth"
                ref="org_name"
              />
              <NsTextInput
                :label="$t('settings.org_country')"
                :helper-text="$t('settings.org_country_helper')"
                placeholder="FR"
                maxlength="2"
                v-model.trim="orgCountry"
                :invalid-message="$t(error.org_country)"
                :disabled="isBusy('certs')"
                class="mg-bottom maxwidth"
                ref="org_country"
              />
              <NsTextInput
                :label="$t('settings.agents_domain')"
                v-model.trim="agentsDomain"
                :placeholder="agentsDomainDefault"
                :helper-text="
                  $t('settings.agents_domain_helper', {
                    domain:
                      agentsDomain || agentsDomainDefault || 'example.org',
                  })
                "
                :invalid-message="$t(error.agents_domain)"
                :disabled="isBusy('certs')"
                class="mg-bottom maxwidth"
                ref="agents_domain"
              />
              <cv-row v-if="errorSection === 'first' && error.configureModule">
                <cv-column>
                  <NsInlineNotification
                    kind="error"
                    :title="$t('action.configure-module')"
                    :description="error.configureModule"
                    :showCloseButton="false"
                  />
                </cv-column>
              </cv-row>
              <NsInlineNotification
                kind="warning"
                :title="$t('settings.certs_final_title')"
                :description="$t('settings.certs_final_description')"
                :showCloseButton="false"
                class="maxwidth"
              />
              <NsButton
                kind="primary"
                :icon="Save20"
                :loading="isSaving('first')"
                :disabled="stillLoading"
                >{{ $t("settings.save") }}</NsButton
              >
            </cv-form>
          </cv-tile>
        </cv-column>
      </cv-row>
    </template>
    <template v-if="isLoaded && isConfigured">
      <cv-row>
        <cv-column class="page-subtitle">
          <h4>{{ $t("settings.console_title") }}</h4>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <cv-form @submit.prevent="saveSection('console')">
              <p class="section-description maxwidth">
                {{
                  isConfigured
                    ? $t("settings.console_description")
                    : $t("settings.console_description_first")
                }}
              </p>
              <NsInlineNotification
                v-if="routeMissing && isConfigured"
                kind="warning"
                :title="$t('settings.route_missing_title')"
                :description="$t('settings.route_missing_description')"
                :showCloseButton="false"
                class="maxwidth"
              />
              <NsTextInput
                :label="$t('settings.host')"
                placeholder="openuem.example.org"
                v-model.trim="host"
                :helper-text="
                  certsLocked
                    ? $t('settings.host_locked_helper')
                    : $t('settings.host_helper')
                "
                :invalid-message="$t(error.host)"
                :disabled="isBusy('console') || certsLocked"
                class="mg-bottom maxwidth"
                ref="host"
              />
              <NsToggle
                value="letsEncrypt"
                :label="core.$t('apps_lets_encrypt.request_https_certificate')"
                v-model="isLetsEncryptEnabled"
                :disabled="isBusy('console')"
                class="mg-bottom"
              >
                <template #tooltip>
                  <div class="mg-bottom-sm">
                    {{ core.$t("apps_lets_encrypt.lets_encrypt_tips") }}
                  </div>
                  <div class="mg-bottom-sm">
                    <cv-link @click="goToCertificates">
                      {{ core.$t("apps_lets_encrypt.go_to_tls_certificates") }}
                    </cv-link>
                  </div>
                </template>
                <template slot="text-left">{{
                  $t("settings.disabled")
                }}</template>
                <template slot="text-right">{{
                  $t("settings.enabled")
                }}</template>
              </NsToggle>
              <NsInlineNotification
                v-if="saved.console.lets_encrypt && !isLetsEncryptEnabled"
                kind="warning"
                :title="
                  core.$t('apps_lets_encrypt.lets_encrypt_disabled_warning')
                "
                :description="
                  core.$t(
                    'apps_lets_encrypt.lets_encrypt_disabled_warning_description',
                    { node: nodeLabel }
                  )
                "
                :showCloseButton="false"
                class="maxwidth"
              />
              <cv-row
                v-if="errorSection === 'console' && error.configureModule"
              >
                <cv-column>
                  <NsInlineNotification
                    kind="error"
                    :title="$t('action.configure-module')"
                    :description="error.configureModule"
                    :showCloseButton="false"
                  />
                </cv-column>
              </cv-row>
              <NsButton
                kind="primary"
                :icon="Save20"
                :loading="isSaving('console')"
                :disabled="stillLoading || !isDirty('console')"
                >{{ $t("settings.save") }}</NsButton
              >
            </cv-form>
          </cv-tile>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column class="page-subtitle">
          <h4>{{ $t("settings.admin_title") }}</h4>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <cv-form @submit.prevent="saveSection('admin')">
              <i18n
                path="settings.admin_description"
                tag="p"
                class="section-description maxwidth"
              >
                <template #account><strong>openuem</strong></template>
              </i18n>
              <NsToggle
                v-if="adminPasswordSet"
                key="changeAdminPassword"
                value="changeAdminPassword"
                :label="$t('settings.change_admin_password')"
                v-model="isChangeAdminPassword"
                :disabled="isBusy('admin')"
                class="mg-bottom"
              >
                <template slot="text-left">{{
                  $t("settings.disabled")
                }}</template>
                <template slot="text-right">{{
                  $t("settings.enabled")
                }}</template>
              </NsToggle>
              <NsPasswordInput
                v-if="isAdminPasswordActive"
                key="adminPassword"
                :newPasswordLabel="$t('settings.admin_password')"
                :confirmPasswordLabel="$t('settings.admin_password_confirm')"
                v-model="adminPassword"
                @passwordValidation="onAdminPasswordValidation"
                :newPasswordInvalidMessage="$t(error.admin_password)"
                :confirmPasswordInvalidMessage="
                  $t(error.admin_password_confirm)
                "
                :passwordHideLabel="core.$t('password.hide_password')"
                :passwordShowLabel="core.$t('password.show_password')"
                :lengthLabel="core.$t('password.long_enough')"
                :lowercaseLabel="core.$t('password.lowercase_letter')"
                :uppercaseLabel="core.$t('password.uppercase_letter')"
                :numberLabel="core.$t('password.number')"
                :symbolLabel="core.$t('password.symbol')"
                :equalLabel="core.$t('password.equal')"
                :focus="focusAdminPassword"
                :minLength="12"
                :disabled="isBusy('admin')"
                class="mg-bottom maxwidth"
              />
              <cv-row v-if="errorSection === 'admin' && error.configureModule">
                <cv-column>
                  <NsInlineNotification
                    kind="error"
                    :title="$t('action.configure-module')"
                    :description="error.configureModule"
                    :showCloseButton="false"
                  />
                </cv-column>
              </cv-row>
              <NsButton
                kind="primary"
                :icon="Save20"
                :loading="isSaving('admin')"
                :disabled="stillLoading || !isDirty('admin')"
                >{{ $t("settings.save") }}</NsButton
              >
            </cv-form>
          </cv-tile>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column class="page-subtitle">
          <h4>{{ $t("settings.sso_title") }}</h4>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <cv-form @submit.prevent="saveSection('sso')">
              <p class="section-description maxwidth">
                {{ $t("settings.sso_description") }}
              </p>
              <NsInlineNotification
                v-if="!userDomains.length"
                kind="info"
                :title="$t('settings.no_user_domain_title')"
                :description="$t('settings.no_user_domain_description')"
                :actionLabel="$t('settings.go_to_domains')"
                @action="goToDomains"
                :showCloseButton="false"
                class="maxwidth"
              />
              <NsComboBox
                v-model="userDomain"
                :key="'domain' + comboKey"
                :options="userDomainOptions"
                auto-highlight
                :title="$t('settings.user_domain')"
                :label="$t('settings.choose_user_domain')"
                :invalid-message="$t(error.user_domain)"
                :disabled="isBusy('sso')"
                class="mg-bottom maxwidth"
                ref="user_domain"
              />
              <NsComboBox
                v-if="isSsoOn"
                v-model="accessGroup"
                :key="'group' + groupsKey"
                :options="groupOptions"
                auto-highlight
                :title="$t('settings.access_group')"
                :label="$t('settings.choose_access_group')"
                :helper-text="$t('settings.access_group_helper')"
                :invalid-message="$t(error.access_group)"
                :disabled="isBusy('sso') || loading.listDomainGroups"
                class="mg-bottom maxwidth"
                ref="access_group"
              />
              <NsInlineNotification
                v-if="error.listDomainGroups"
                kind="error"
                :title="$t('action.list-domain-groups')"
                :description="error.listDomainGroups"
                :showCloseButton="false"
                class="maxwidth"
              />
              <cv-row v-if="errorSection === 'sso' && error.configureModule">
                <cv-column>
                  <NsInlineNotification
                    kind="error"
                    :title="$t('action.configure-module')"
                    :description="error.configureModule"
                    :showCloseButton="false"
                  />
                </cv-column>
              </cv-row>
              <NsButton
                kind="primary"
                :icon="Save20"
                :loading="isSaving('sso')"
                :disabled="stillLoading || !isDirty('sso')"
                >{{ $t("settings.save") }}</NsButton
              >
            </cv-form>
          </cv-tile>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column class="page-subtitle">
          <h4>{{ $t("settings.rustdesk_title") }}</h4>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <cv-form @submit.prevent="saveSection('rustdesk')">
              <p class="section-description maxwidth">
                {{ $t("settings.rustdesk_description") }}
              </p>
              <NsToggle
                key="rustdeskEnabled"
                value="rustdeskEnabled"
                :label="$t('settings.rustdesk_enabled')"
                v-model="isRustdeskEnabled"
                :disabled="isBusy('rustdesk')"
                class="mg-bottom"
              >
                <template slot="text-left">{{
                  $t("settings.disabled")
                }}</template>
                <template slot="text-right">{{
                  $t("settings.enabled")
                }}</template>
              </NsToggle>
              <NsTextInput
                v-if="isRustdeskEnabled"
                type="number"
                :min="rustdeskPortMin"
                :max="rustdeskPortMax"
                v-model.number="rustdeskPort"
                :label="$t('settings.rustdesk_port')"
                :helper-text="
                  $t('settings.rustdesk_port_helper', rustdeskPortValues)
                "
                :invalid-message="
                  $t(error.rustdesk_port, { port: rustdeskSuggestedPort })
                "
                :disabled="isBusy('rustdesk')"
                class="mg-bottom maxwidth"
                ref="rustdesk_port"
              />
              <NsInlineNotification
                v-if="rustdeskSaved"
                kind="info"
                :title="$t('settings.rustdesk_values_title')"
                :description="$t('settings.rustdesk_values_description')"
                :actionLabel="$t('settings.go_to_agents')"
                @action="goToAppPage(instanceName, 'agents')"
                :showCloseButton="false"
                class="maxwidth"
              />
              <cv-row
                v-if="errorSection === 'rustdesk' && error.configureModule"
              >
                <cv-column>
                  <NsInlineNotification
                    kind="error"
                    :title="$t('action.configure-module')"
                    :description="error.configureModule"
                    :showCloseButton="false"
                  />
                </cv-column>
              </cv-row>
              <NsButton
                kind="primary"
                :icon="Save20"
                :loading="isSaving('rustdesk')"
                :disabled="stillLoading || !isDirty('rustdesk')"
                >{{ $t("settings.save") }}</NsButton
              >
            </cv-form>
          </cv-tile>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column class="page-subtitle">
          <h4>{{ $t("settings.notifications_title") }}</h4>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <cv-form @submit.prevent="saveSection('notifications')">
              <p class="section-description maxwidth">
                {{ $t("settings.notifications_description") }}
              </p>
              <NsInlineNotification
                v-if="smarthostEnabled"
                kind="info"
                :title="$t('settings.smarthost_configured_title')"
                :description="
                  $t('settings.smarthost_configured_description', {
                    host: smarthostHost,
                    port: smarthostPort,
                  })
                "
                :showCloseButton="false"
                class="maxwidth"
              />
              <NsInlineNotification
                v-else
                kind="warning"
                :title="$t('settings.smarthost_missing_title')"
                :description="$t('settings.smarthost_missing_description')"
                :actionLabel="$t('settings.go_to_smarthost')"
                @action="goToSmarthost"
                :showCloseButton="false"
                class="maxwidth"
              />
              <NsTextInput
                :label="$t('settings.mail_from')"
                :placeholder="'noreply@' + (host || 'example.org')"
                :helper-text="$t('settings.mail_from_helper')"
                v-model.trim="mailFrom"
                :invalid-message="$t(error.mail_from)"
                :disabled="isBusy('notifications')"
                class="mg-bottom maxwidth"
                ref="mail_from"
              />
              <cv-row
                v-if="errorSection === 'notifications' && error.configureModule"
              >
                <cv-column>
                  <NsInlineNotification
                    kind="error"
                    :title="$t('action.configure-module')"
                    :description="error.configureModule"
                    :showCloseButton="false"
                  />
                </cv-column>
              </cv-row>
              <NsButton
                kind="primary"
                :icon="Save20"
                :loading="isSaving('notifications')"
                :disabled="stillLoading || !isDirty('notifications')"
                >{{ $t("settings.save") }}</NsButton
              >
            </cv-form>
          </cv-tile>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column class="page-subtitle">
          <h4>{{ $t("settings.certs_title") }}</h4>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <cv-form @submit.prevent="saveSection('certs')">
              <p class="section-description maxwidth">
                {{ $t("settings.certs_description") }}
              </p>
              <template v-if="certsLocked">
                <NsInlineNotification
                  kind="warning"
                  :title="$t('settings.certs_locked_title')"
                  :description="
                    $tc('settings.certs_locked_description', agentsCount, {
                      count: agentsCount,
                    })
                  "
                  :showCloseButton="false"
                  class="maxwidth"
                />
                <div class="locked-values">
                  <div
                    v-for="item in lockedValues"
                    :key="item.label"
                    class="locked-value"
                  >
                    <span class="locked-label">{{ item.label }}</span>
                    <span>{{ item.value || "-" }}</span>
                  </div>
                </div>
              </template>
              <template v-else>
                <NsInlineNotification
                  kind="warning"
                  :title="$t('settings.certs_final_title')"
                  :description="$t('settings.certs_final_description')"
                  :showCloseButton="false"
                  class="maxwidth"
                />
                <NsTextInput
                  type="number"
                  min="1024"
                  max="65535"
                  v-model.number="natsPort"
                  :label="$t('settings.nats_port')"
                  :helper-text="$t('settings.nats_port_helper')"
                  :invalid-message="$t(error.nats_port)"
                  :disabled="isBusy('certs')"
                  class="mg-bottom maxwidth"
                  ref="nats_port"
                />
                <NsTextInput
                  :label="$t('settings.org_name')"
                  v-model.trim="orgName"
                  :invalid-message="$t(error.org_name)"
                  :disabled="isBusy('certs')"
                  class="mg-bottom maxwidth"
                  ref="org_name"
                />
                <NsTextInput
                  :label="$t('settings.org_country')"
                  :helper-text="$t('settings.org_country_helper')"
                  placeholder="FR"
                  maxlength="2"
                  v-model.trim="orgCountry"
                  :invalid-message="$t(error.org_country)"
                  :disabled="isBusy('certs')"
                  class="mg-bottom maxwidth"
                  ref="org_country"
                />
                <NsTextInput
                  :label="$t('settings.agents_domain')"
                  v-model.trim="agentsDomain"
                  :placeholder="agentsDomainDefault"
                  :helper-text="
                    $t('settings.agents_domain_helper', {
                      domain:
                        agentsDomain || agentsDomainDefault || 'example.org',
                    })
                  "
                  :invalid-message="$t(error.agents_domain)"
                  :disabled="isBusy('certs')"
                  class="mg-bottom maxwidth"
                  ref="agents_domain"
                />
                <cv-row
                  v-if="errorSection === 'certs' && error.configureModule"
                >
                  <cv-column>
                    <NsInlineNotification
                      kind="error"
                      :title="$t('action.configure-module')"
                      :description="error.configureModule"
                      :showCloseButton="false"
                    />
                  </cv-column>
                </cv-row>
                <NsButton
                  kind="primary"
                  :icon="Save20"
                  :loading="isSaving('certs')"
                  :disabled="stillLoading || !isDirty('certs')"
                  >{{ $t("settings.save") }}</NsButton
                >
              </template>
            </cv-form>
          </cv-tile>
        </cv-column>
      </cv-row>
    </template>
  </cv-grid>
</template>

<script>
import to from "await-to-js";
import { mapState } from "vuex";
import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";
import ModuleTask from "@/mixins/moduleTask";
import { passwordError } from "@/lib/password";

// Same characters the backend refuses in the certificate fields
const DN_FORBIDDEN = /[,"'\\=+<>;#]/;
const NO_DOMAIN = "-";
// Same range as the backend: the five TCP ports stay below the cluster port range
const RUSTDESK_PORT_MIN = 1025;
const RUSTDESK_PORT_MAX = 19996;

// Likely region of the browser language: "fr" gives FR, "en" gives US. Only a proposal
function browserCountry() {
  try {
    const region = new Intl.Locale(navigator.language).maximize().region;
    return /^[A-Z]{2}$/.test(region) ? region : "";
  } catch (e) {
    return "";
  }
}

export default {
  name: "Settings",
  mixins: [
    TaskService,
    IconService,
    UtilService,
    QueryParamService,
    PageTitleService,
    ModuleTask,
  ],
  pageTitle() {
    return this.$t("settings.title") + " - " + this.appName;
  },
  data() {
    return {
      q: {
        page: "settings",
      },
      urlCheckInterval: null,
      firstError: "",
      host: "",
      configuredHost: "",
      isLetsEncryptEnabled: false,
      natsPort: 0,
      orgName: "",
      agentsDomain: "",
      agentsDomainDefault: "",
      orgCountry: "",
      isLoaded: false,
      errorSection: "",
      savingSection: "",
      agentsCount: 0,
      certsLocked: false,
      routeMissing: false,
      adminPasswordSet: false,
      adminPassword: "",
      adminPasswordValidation: null,
      focusAdminPassword: { element: "" },
      isChangeAdminPassword: false,
      // Empty until the configuration is loaded: NsComboBox shows the raw value otherwise
      userDomain: "",
      userDomains: [],
      userDomainOptions: [],
      accessGroup: "",
      pendingAccessGroup: "",
      groupOptions: [],
      comboKey: 0,
      groupsKey: 0,
      mailFrom: "",
      smarthostEnabled: true,
      smarthostHost: "",
      smarthostPort: 587,
      nodeLabel: "",
      saved: {
        console: { host: "", lets_encrypt: false },
        certs: { natsPort: 0, orgName: "", orgCountry: "", agentsDomain: "" },
        notifications: { mailFrom: "" },
        rustdesk: { enabled: false, port: 0 },
        sso: { userDomain: "", accessGroup: "" },
      },
      isRustdeskEnabled: false,
      rustdeskPort: 0,
      rustdeskSaved: false,
      rustdeskSuggestedPort: "",
      rustdeskPortMin: RUSTDESK_PORT_MIN,
      rustdeskPortMax: RUSTDESK_PORT_MAX,
      loading: {
        getConfiguration: false,
        configureModule: false,
        listDomainGroups: false,
      },
      error: {
        getConfiguration: "",
        configureModule: "",
        listDomainGroups: "",
        host: "",
        nats_port: "",
        org_name: "",
        agents_domain: "",
        org_country: "",
        admin_password: "",
        admin_password_confirm: "",
        user_domain: "",
        access_group: "",
        mail_from: "",
        rustdesk_port: "",
      },
    };
  },
  watch: {
    adminPassword() {
      this.error.admin_password = "";
      this.error.admin_password_confirm = "";
    },
    isChangeAdminPassword() {
      this.adminPassword = "";
      this.error.admin_password = "";
      this.error.admin_password_confirm = "";
    },
    orgCountry(value) {
      const upper = value.toUpperCase();
      if (upper !== value) {
        this.orgCountry = upper;
      }
    },
    userDomain(domain) {
      this.error.user_domain = "";
      this.accessGroup = "";
      this.error.access_group = "";
      if (!domain || domain === NO_DOMAIN) {
        this.groupOptions = [];
        // No group list will load, so nothing is pending. The empty reset of a reload keeps it
        if (domain === NO_DOMAIN) {
          this.pendingAccessGroup = "";
        }
        return;
      }
      this.listDomainGroups(domain);
    },
  },
  computed: {
    ...mapState(["instanceName", "core", "appName"]),
    stillLoading() {
      return this.loading.getConfiguration || this.loading.configureModule;
    },
    // The first setup saves three sections at once
    sectionsOf() {
      return {
        first: ["console", "admin", "certs"],
      };
    },
    isConfigured() {
      return this.configuredHost !== "";
    },
    rustdeskPortValues() {
      const p = Number.isInteger(this.rustdeskPort) ? this.rustdeskPort : 0;
      return {
        tcpFirst: p - 1,
        tcpLast: p + 3,
        udp: p,
        min: RUSTDESK_PORT_MIN,
        max: RUSTDESK_PORT_MAX,
      };
    },
    isSsoOn() {
      return !!this.userDomain && this.userDomain !== NO_DOMAIN;
    },
    lockedValues() {
      return [
        { label: this.$t("settings.host"), value: this.host },
        { label: this.$t("settings.nats_port"), value: this.natsPort },
        { label: this.$t("settings.org_name"), value: this.orgName },
        { label: this.$t("settings.org_country"), value: this.orgCountry },
        {
          label: this.$t("settings.agents_domain"),
          value: this.agentsDomain || this.agentsDomainDefault,
        },
      ];
    },
    isAdminPasswordActive() {
      // Before the first load, every module looks unconfigured
      // A reload after a section save must not unmount a password typed in the admin section
      if (!this.isLoaded) {
        return false;
      }
      return !this.adminPasswordSet || this.isChangeAdminPassword;
    },
  },
  created() {
    this.getConfiguration();
    this.getNodeLabel();
  },
  beforeRouteEnter(to, from, next) {
    next((vm) => {
      vm.watchQueryData(vm);
      vm.urlCheckInterval = vm.initUrlBindingForApp(vm, vm.q.page);
    });
  },
  beforeRouteLeave(to, from, next) {
    clearInterval(this.urlCheckInterval);
    next();
  },
  methods: {
    isSaving(section) {
      return this.loading.configureModule && this.savingSection === section;
    },
    // Only the section being saved is locked, the others stay editable
    isBusy(section) {
      return (
        this.loading.getConfiguration ||
        (this.loading.configureModule &&
          (this.savingSection === section || this.savingSection === "first"))
      );
    },
    // True when the section differs from the last loaded or saved values
    isDirty(section) {
      const s = this.saved;
      if (section === "console") {
        return (
          (!this.certsLocked && this.host !== s.console.host) ||
          this.isLetsEncryptEnabled !== s.console.lets_encrypt
        );
      }
      if (section === "certs") {
        return (
          this.natsPort !== s.certs.natsPort ||
          this.orgName !== s.certs.orgName ||
          this.orgCountry !== s.certs.orgCountry ||
          this.agentsDomain !== s.certs.agentsDomain
        );
      }
      if (section === "notifications") {
        return this.mailFrom !== s.notifications.mailFrom;
      }
      if (section === "rustdesk") {
        return (
          this.isRustdeskEnabled !== s.rustdesk.enabled ||
          (this.isRustdeskEnabled && this.rustdeskPort !== s.rustdesk.port)
        );
      }
      if (section === "sso") {
        // The group fills in after the groups load, so the section is not dirty before that
        if (this.loading.listDomainGroups || this.pendingAccessGroup) {
          return false;
        }
        return (
          this.userDomain !== s.sso.userDomain ||
          this.accessGroup !== s.sso.accessGroup
        );
      }
      if (section === "admin") {
        return this.isAdminPasswordActive && this.adminPassword !== "";
      }
      return true;
    },
    isPort(value) {
      return Number.isInteger(value) && value >= 1024 && value <= 65535;
    },
    onAdminPasswordValidation(validation) {
      this.adminPasswordValidation = validation;
    },
    goToCertificates() {
      this.core.$router.push("/settings/tls-certificates");
    },
    goToDomains() {
      this.core.$router.push("/domains");
    },
    goToSmarthost() {
      this.core.$router.push("/settings/smarthost");
    },
    getNodeLabel() {
      this.runModuleTask({
        action: "get-status",
        completed: (status) => {
          this.nodeLabel = status.node_ui_name || status.node;
        },
        // The warning only loses the node name, so log and go on
        aborted: (message) => console.error("get-status", message),
        failed: (message) => console.error("get-status", message),
      });
    },
    getConfiguration(section = "all") {
      this.loading.getConfiguration = true;
      this.error.getConfiguration = "";
      const fail = (message) => {
        this.error.getConfiguration = message;
        this.loading.getConfiguration = false;
      };
      this.runModuleTask({
        action: "get-configuration",
        completed: (config) => this.getConfigurationCompleted(config, section),
        aborted: fail,
        failed: fail,
      });
    },
    // A section save refreshes only its own values: edits in the other sections stay as typed
    getConfigurationCompleted(config, section) {
      const all = section === "all";
      const has = (name) => all || section === name;
      this.configuredHost = config.host;
      this.agentsCount = config.agents_count;
      this.certsLocked = config.certs_locked;
      this.routeMissing = config.route_missing;
      this.adminPasswordSet = config.admin_password_set;
      this.smarthostEnabled = config.smarthost_enabled;
      this.smarthostHost = config.smarthost_host;
      this.smarthostPort = config.smarthost_port;
      this.agentsDomainDefault = config.agents_domain_default;
      if (has("console")) {
        this.host = config.host;
        this.isLetsEncryptEnabled = config.lets_encrypt;
        this.saved.console = {
          host: config.host,
          lets_encrypt: config.lets_encrypt,
        };
      }
      if (has("certs")) {
        this.natsPort = config.nats_port;
        this.orgName = config.org_name;
        // First configure: the country is required, propose one and show it instead of failing on save.
        // Locked values are never guessed: a change there refuses the whole save
        const firstConfigure = !config.org_country && !config.certs_locked;
        this.orgCountry = firstConfigure
          ? browserCountry()
          : config.org_country;
        this.agentsDomain = config.agents_domain;
        this.saved.certs = {
          natsPort: this.natsPort,
          orgName: this.orgName,
          orgCountry: this.orgCountry,
          agentsDomain: this.agentsDomain,
        };
      }
      if (has("notifications")) {
        this.mailFrom = config.mail_from;
        this.saved.notifications = { mailFrom: config.mail_from };
      }
      if (has("rustdesk")) {
        this.isRustdeskEnabled = config.rustdesk_enabled;
        this.rustdeskSaved = config.rustdesk_enabled;
        this.rustdeskPort = config.rustdesk_port;
        this.saved.rustdesk = {
          enabled: config.rustdesk_enabled,
          port: config.rustdesk_port,
        };
      }
      this.isLoaded = true;
      this.loading.getConfiguration = false;
      if (has("sso")) {
        this.userDomains = config.user_domains;
        this.userDomainOptions = [
          {
            name: NO_DOMAIN,
            label: this.$t("settings.sso_disabled"),
            value: NO_DOMAIN,
          },
          ...config.user_domains.map((domain) => ({
            name: domain,
            label: domain,
            value: domain,
          })),
        ];
        this.pendingAccessGroup = config.access_group;
        this.saved.sso = {
          userDomain: config.user_domain || NO_DOMAIN,
          accessGroup: config.access_group,
        };
        this.comboKey++;
        // Reset first so the domain watcher fires again and reloads the groups
        this.userDomain = "";
        // The combo box must exist with its options before it gets a value
        this.$nextTick(() => {
          this.userDomain = config.user_domain || NO_DOMAIN;
        });
      }
      if (all) {
        this.$nextTick(() => this.focusElement("host"));
      }
    },
    async listDomainGroups(domain) {
      this.loading.listDomainGroups = true;
      this.error.listDomainGroups = "";
      const taskAction = "list-domain-groups";
      const eventId = this.getUuid();
      const fail = (message) => {
        this.error.listDomainGroups = message;
        this.loading.listDomainGroups = false;
        // Without the list the saved group can never be restored, do not block the Save button
        this.pendingAccessGroup = "";
      };
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        (taskResult, taskContext) => {
          console.error(`${taskContext.action} aborted`, taskResult);
          fail(this.$t("error.generic_error"));
        }
      );
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        (taskContext, taskResult) =>
          this.listDomainGroupsCompleted(domain, taskResult.output)
      );
      const res = await to(
        this.createClusterTaskForApp({
          action: taskAction,
          data: { domain },
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      if (res[0]) {
        console.error(`error creating task ${taskAction}`, res[0]);
        fail(this.getErrorMessage(res[0]));
      }
    },
    listDomainGroupsCompleted(domain, output) {
      this.loading.listDomainGroups = false;
      // The user may have picked another domain while this one was loading
      if (domain !== this.userDomain) {
        return;
      }
      this.groupOptions = output.groups.map((g) => ({
        name: g.group,
        label: g.group,
        value: g.group,
      }));
      const wanted = this.pendingAccessGroup;
      this.pendingAccessGroup = "";
      this.groupsKey++;
      // The combo box must exist with its options before it gets a value
      this.$nextTick(() => {
        if (this.groupOptions.some((o) => o.value === wanted)) {
          this.accessGroup = wanted;
        }
      });
    },
    validateSection(section) {
      this.clearErrors(this);
      this.firstError = "";
      const parts = this.sectionsOf[section] || [section];
      if (parts.includes("console") && !this.certsLocked) {
        if (!this.host) {
          this.setError("host", "common.required");
        } else if (!this.host.includes(".")) {
          this.setError("host", "settings.host_invalid");
        }
      }
      if (parts.includes("admin") && this.isAdminPasswordActive) {
        const v = this.adminPasswordValidation;
        const error = passwordError(this.adminPassword);
        // The password takes the focus only when no field above it is invalid
        const focusPassword = !this.firstError;
        if (error) {
          this.error.admin_password = error;
          if (focusPassword) {
            this.focusAdminPassword = { element: "newPassword" };
          }
          this.firstError = this.firstError || "admin_password";
        } else if (!v || !v.isEqualOk) {
          this.error.admin_password_confirm = "settings.password_mismatch";
          if (focusPassword) {
            this.focusAdminPassword = { element: "confirmPassword" };
          }
          this.firstError = this.firstError || "admin_password";
        }
      }
      // After the admin block, so the password keeps the focus over the certificate fields
      if (parts.includes("certs") && !this.certsLocked) {
        this.validateCerts();
      }
      if (parts.includes("sso") && this.isSsoOn && !this.accessGroup) {
        this.setError("access_group", "settings.access_group_required");
      }
      if (
        parts.includes("notifications") &&
        this.mailFrom &&
        !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(this.mailFrom)
      ) {
        this.setError("mail_from", "settings.mail_from_invalid");
      }
      if (
        parts.includes("rustdesk") &&
        this.isRustdeskEnabled &&
        !(
          Number.isInteger(this.rustdeskPort) &&
          this.rustdeskPort >= RUSTDESK_PORT_MIN &&
          this.rustdeskPort <= RUSTDESK_PORT_MAX
        )
      ) {
        this.setError("rustdesk_port", "settings.rustdesk_port_range");
      }
      if (this.firstError && !this.firstError.endsWith("password")) {
        this.focusElement(this.firstError);
      }
      return !this.firstError;
    },
    validateCerts() {
      if (!this.isPort(this.natsPort)) {
        this.setError("nats_port", "settings.nats_port_range");
      }
      if (!this.orgName) {
        this.setError("org_name", "common.required");
      }
      if (!/^[A-Z]{2}$/.test(this.orgCountry)) {
        this.setError("org_country", "settings.org_country_invalid");
      }
      if (this.orgName && DN_FORBIDDEN.test(this.orgName)) {
        this.setError("org_name", "settings.forbidden_characters");
      }
      if (
        this.agentsDomain &&
        !/^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$/i.test(
          this.agentsDomain
        )
      ) {
        this.setError("agents_domain", "settings.agents_domain_invalid");
      }
    },
    setError(field, key) {
      this.error[field] = key;
      this.firstError = this.firstError || field;
    },
    configureModuleValidationFailed(validationErrors) {
      this.loading.configureModule = false;
      let focusAlreadySet = false;
      const hidden = [];
      for (const validationError of validationErrors) {
        const param = validationError.parameter;
        // A key, translated by the template like the client side errors
        this.error[param] = "settings." + validationError.error;
        if (param === "rustdesk_port") {
          this.rustdeskSuggestedPort = validationError.suggested_port || "";
          if (!this.rustdeskSuggestedPort) {
            this.error[param] = "settings.rustdesk_ports_in_use_no_free";
          }
        }
        if (param !== "admin_password" && !this.$refs[param]) {
          // No input shows this error: locked or removed field
          const message = this.$t(this.error[param]);
          const label = this.$te("settings." + param)
            ? this.$t("settings." + param) + ": "
            : "";
          hidden.push(label + message);
          continue;
        }
        if (!focusAlreadySet) {
          if (param === "admin_password") {
            this.focusAdminPassword = { element: "newPassword" };
          } else {
            this.focusElement(param);
          }
          focusAlreadySet = true;
        }
      }
      this.errorSection = this.savingSection;
      this.error.configureModule = hidden.join(". ");
    },
    sectionData(section) {
      const data = {};
      if (section === "console") {
        if (!this.certsLocked) {
          data.host = this.host;
        }
        data.lets_encrypt = this.isLetsEncryptEnabled;
      } else if (section === "admin") {
        data.admin_password = this.adminPassword;
      } else if (section === "sso") {
        data.user_domain = this.isSsoOn ? this.userDomain : "";
        data.access_group = this.isSsoOn ? this.accessGroup : "";
      } else if (section === "rustdesk") {
        data.rustdesk_enabled = this.isRustdeskEnabled;
        if (this.isRustdeskEnabled) {
          data.rustdesk_port = this.rustdeskPort;
        }
      } else if (section === "notifications") {
        data.mail_from = this.mailFrom;
      } else if (section === "certs") {
        data.nats_port = this.natsPort;
        data.org_name = this.orgName;
        data.org_country = this.orgCountry;
        data.agents_domain = this.agentsDomain;
      }
      return data;
    },
    saveSection(section) {
      if (this.stillLoading || !this.validateSection(section)) {
        return;
      }
      this.savingSection = section;
      this.loading.configureModule = true;
      this.error.configureModule = "";
      this.errorSection = "";
      const parts = this.sectionsOf[section] || [section];
      const data = Object.assign({}, ...parts.map(this.sectionData));
      const fail = (message) => {
        this.errorSection = section;
        this.error.configureModule = message;
        this.loading.configureModule = false;
      };
      this.runModuleTask({
        action: "configure-module",
        data,
        title: this.$t("settings.configuring"),
        description: this.$t("settings.instance_configuration", {
          instance: this.instanceName,
        }),
        isNotificationHidden: false,
        completed: () => this.configureModuleCompleted(section),
        validationFailed: this.configureModuleValidationFailed,
        aborted: fail,
        failed: fail,
      });
    },
    configureModuleCompleted(section) {
      this.loading.configureModule = false;
      if (section === "first" || section === "admin") {
        this.adminPassword = "";
        this.isChangeAdminPassword = false;
      }
      this.getConfiguration(section === "first" ? "all" : section);
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.mg-bottom {
  margin-bottom: $spacing-06;
}

.mg-bottom-md {
  margin-bottom: $spacing-05;
}

.mg-top {
  margin-top: $spacing-07;
}

.maxwidth {
  max-width: 38rem;
}

.section-description {
  margin-bottom: $spacing-05;
}

.locked-value {
  margin-bottom: $spacing-03;
}

.locked-label {
  display: inline-block;
  min-width: 14rem;
  font-weight: 600;
}
</style>
