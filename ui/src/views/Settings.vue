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
    <cv-row>
      <cv-column>
        <cv-tile light>
          <cv-form @submit.prevent="configureModule">
            <!-- console -->
            <h4 class="section-title">{{ $t("settings.console_title") }}</h4>
            <p class="section-description maxwidth">
              {{
                isConfigured
                  ? $t("settings.console_description")
                  : $t("settings.console_description_first")
              }}
            </p>
            <NsInlineNotification
              v-if="routeMissing && isConfigured && !loading.getConfiguration"
              kind="warning"
              :title="$t('settings.route_missing_title')"
              :description="$t('settings.route_missing_description')"
              :showCloseButton="false"
              class="maxwidth"
            />
            <NsInlineNotification
              v-if="certsLocked"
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
            <NsTextInput
              :label="$t('settings.host')"
              placeholder="openuem.example.org"
              v-model.trim="host"
              :helper-text="$t('settings.host_helper')"
              :invalid-message="$t(error.host)"
              :disabled="stillLoading || certsLocked"
              class="mg-bottom maxwidth"
              ref="host"
            />
            <NsToggle
              value="letsEncrypt"
              :label="core.$t('apps_lets_encrypt.request_https_certificate')"
              v-model="isLetsEncryptEnabled"
              :disabled="stillLoading"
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

            <!-- administrator -->
            <h4 class="section-title">{{ $t("settings.admin_title") }}</h4>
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
              :disabled="stillLoading"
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
              :confirmPasswordInvalidMessage="$t(error.admin_password_confirm)"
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
              :disabled="stillLoading"
              class="mg-bottom maxwidth"
            />

            <!-- single sign-on -->
            <h4 class="section-title">{{ $t("settings.sso_title") }}</h4>
            <p class="section-description maxwidth">
              {{ $t("settings.sso_description") }}
            </p>
            <NsInlineNotification
              v-if="!userDomains.length && !loading.getConfiguration"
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
              :disabled="stillLoading"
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
              :disabled="stillLoading || loading.listDomainGroups"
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

            <!-- remote assistance with RustDesk -->
            <h4 class="section-title">{{ $t("settings.rustdesk_title") }}</h4>
            <p class="section-description maxwidth">
              {{ $t("settings.rustdesk_description") }}
            </p>
            <NsToggle
              key="rustdeskEnabled"
              value="rustdeskEnabled"
              :label="$t('settings.rustdesk_enabled')"
              v-model="isRustdeskEnabled"
              :disabled="stillLoading"
              class="mg-bottom"
            >
              <template slot="text-left">{{
                $t("settings.disabled")
              }}</template>
              <template slot="text-right">{{
                $t("settings.enabled")
              }}</template>
            </NsToggle>
            <template v-if="isRustdeskEnabled">
              <NsTextInput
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
                :disabled="stillLoading"
                class="mg-bottom maxwidth"
                ref="rustdesk_port"
              />
              <div
                v-if="rustdeskKey && rustdeskSaved"
                class="locked-values mg-bottom maxwidth"
              >
                <div class="locked-value">
                  <span class="locked-label">{{
                    $t("settings.rustdesk_id_server")
                  }}</span>
                  <span>{{ configuredHost }}:{{ rustdeskSavedPort }}</span>
                </div>
                <div class="locked-value">
                  <span class="locked-label">{{
                    $t("settings.rustdesk_relay_server")
                  }}</span>
                  <span>{{ configuredHost }}:{{ rustdeskSavedPort + 1 }}</span>
                </div>
                <div class="locked-value">
                  <span class="locked-label">{{
                    $t("settings.rustdesk_key")
                  }}</span>
                  <span class="rustdesk-key">{{ rustdeskKey }}</span>
                </div>
              </div>
            </template>

            <!-- notifications -->
            <h4 class="section-title">
              {{ $t("settings.notifications_title") }}
            </h4>
            <p class="section-description maxwidth">
              {{ $t("settings.notifications_description") }}
            </p>
            <NsInlineNotification
              v-if="!smarthostEnabled && !loading.getConfiguration"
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
              :disabled="stillLoading"
              class="mg-bottom maxwidth"
              ref="mail_from"
            />

            <!-- advanced: values written in the agent certificates -->
            <cv-accordion
              class="mg-bottom maxwidth"
              @change="isAdvancedOpen = $event.state[0]"
            >
              <cv-accordion-item :open="isAdvancedOpen">
                <template slot="title">{{
                  $t("settings.advanced_title")
                }}</template>
                <template slot="content">
                  <p class="section-description">
                    {{ $t("settings.advanced_description") }}
                  </p>
                  <div v-if="certsLocked" class="locked-values">
                    <div
                      v-for="item in lockedValues"
                      :key="item.label"
                      class="locked-value"
                    >
                      <span class="locked-label">{{ item.label }}</span>
                      <span>{{ item.value || "-" }}</span>
                    </div>
                  </div>
                  <template v-else>
                    <NsTextInput
                      type="number"
                      min="1024"
                      max="65535"
                      v-model.number="natsPort"
                      :label="$t('settings.nats_port')"
                      :helper-text="$t('settings.nats_port_helper')"
                      :invalid-message="$t(error.nats_port)"
                      :disabled="stillLoading"
                      class="mg-bottom"
                      ref="nats_port"
                    />
                    <NsTextInput
                      :label="$t('settings.org_name')"
                      v-model.trim="orgName"
                      :invalid-message="$t(error.org_name)"
                      :disabled="stillLoading"
                      class="mg-bottom"
                      ref="org_name"
                    />
                    <NsTextInput
                      :label="$t('settings.org_country')"
                      :helper-text="$t('settings.org_country_helper')"
                      placeholder="FR"
                      maxlength="2"
                      v-model.trim="orgCountry"
                      :invalid-message="$t(error.org_country)"
                      :disabled="stillLoading"
                      class="mg-bottom"
                      ref="org_country"
                    />
                    <NsTextInput
                      :label="$t('settings.agents_domain')"
                      v-model.trim="agentsDomain"
                      :placeholder="agentsDomainDefault"
                      :helper-text="
                        $t('settings.agents_domain_helper', {
                          domain:
                            agentsDomain ||
                            agentsDomainDefault ||
                            'example.org',
                        })
                      "
                      :invalid-message="$t(error.agents_domain)"
                      :disabled="stillLoading"
                      class="mg-bottom"
                      ref="agents_domain"
                    />
                  </template>
                </template>
              </cv-accordion-item>
            </cv-accordion>

            <cv-row v-if="error.configureModule">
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
              :loading="loading.configureModule"
              :disabled="stillLoading"
              >{{ $t("settings.save") }}</NsButton
            >
          </cv-form>
        </cv-tile>
      </cv-column>
    </cv-row>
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

// Fields inside the advanced section: it must open before one of them gets the focus
const ADVANCED_FIELDS = [
  "nats_port",
  "org_name",
  "org_country",
  "agents_domain",
];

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
      isAdvancedOpen: false,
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
      isRustdeskEnabled: false,
      rustdeskPort: 0,
      rustdeskSaved: false,
      rustdeskSavedPort: 0,
      rustdeskKey: "",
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
      // Before the configuration loads, every module looks unconfigured
      if (this.loading.getConfiguration) {
        return false;
      }
      return !this.adminPasswordSet || this.isChangeAdminPassword;
    },
  },
  created() {
    this.getConfiguration();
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
    getConfiguration() {
      this.loading.getConfiguration = true;
      this.error.getConfiguration = "";
      const fail = (message) => {
        this.error.getConfiguration = message;
        this.loading.getConfiguration = false;
      };
      this.runModuleTask({
        action: "get-configuration",
        completed: this.getConfigurationCompleted,
        aborted: fail,
        failed: fail,
      });
    },
    getConfigurationCompleted(config) {
      this.host = config.host;
      this.configuredHost = config.host;
      this.isLetsEncryptEnabled = config.lets_encrypt;
      this.natsPort = config.nats_port;
      this.orgName = config.org_name;
      // First configure: the country is required, propose one and show it instead of failing on save.
      // Locked values are never guessed: a change there refuses the whole save
      const firstConfigure = !config.org_country && !config.certs_locked;
      this.orgCountry = firstConfigure ? browserCountry() : config.org_country;
      this.isAdvancedOpen = firstConfigure;
      this.agentsDomain = config.agents_domain;
      this.agentsDomainDefault = config.agents_domain_default;
      this.agentsCount = config.agents_count;
      this.certsLocked = config.certs_locked;
      this.routeMissing = config.route_missing;
      this.adminPasswordSet = config.admin_password_set;
      this.mailFrom = config.mail_from;
      this.smarthostEnabled = config.smarthost_enabled;
      this.isRustdeskEnabled = config.rustdesk_enabled;
      this.rustdeskSaved = config.rustdesk_enabled;
      this.rustdeskPort = config.rustdesk_port;
      this.rustdeskSavedPort = config.rustdesk_port;
      this.rustdeskKey = config.rustdesk_key;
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
      this.comboKey++;
      this.loading.getConfiguration = false;
      // Reset first so the domain watcher fires again and reloads the groups
      this.userDomain = "";
      // The combo box must exist with its options before it gets a value
      this.$nextTick(() => {
        this.userDomain = config.user_domain || NO_DOMAIN;
        this.focusElement("host");
      });
    },
    async listDomainGroups(domain) {
      this.loading.listDomainGroups = true;
      this.error.listDomainGroups = "";
      const taskAction = "list-domain-groups";
      const eventId = this.getUuid();
      const fail = (message) => {
        this.error.listDomainGroups = message;
        this.loading.listDomainGroups = false;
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
    validateConfigureModule() {
      this.clearErrors(this);
      this.firstError = "";
      if (!this.host || !this.host.includes(".")) {
        this.setError("host", "common.required");
      }
      // Locked fields have no input: they keep their saved values
      if (!this.certsLocked) {
        this.validateAdvanced();
      }
      if (this.isAdminPasswordActive) {
        const v = this.adminPasswordValidation;
        const error = passwordError(this.adminPassword);
        if (error) {
          this.error.admin_password = error;
          this.focusAdminPassword = { element: "newPassword" };
          this.firstError = this.firstError || "admin_password";
        } else if (!v || !v.isEqualOk) {
          this.error.admin_password_confirm = "settings.password_mismatch";
          this.focusAdminPassword = { element: "confirmPassword" };
          this.firstError = this.firstError || "admin_password";
        }
      }
      if (this.isSsoOn && !this.accessGroup) {
        this.setError("access_group", "settings.access_group_required");
      }
      if (this.mailFrom && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(this.mailFrom)) {
        this.setError("mail_from", "settings.mail_from_invalid");
      }
      if (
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
        this.focusField(this.firstError);
      }
      return !this.firstError;
    },
    validateAdvanced() {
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
    focusField(field) {
      if (ADVANCED_FIELDS.includes(field)) {
        this.isAdvancedOpen = true;
        this.$nextTick(() => this.focusElement(field));
      } else {
        this.focusElement(field);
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
            this.focusField(param);
          }
          focusAlreadySet = true;
        }
      }
      this.error.configureModule = hidden.join(". ");
    },
    configureModule() {
      if (!this.validateConfigureModule()) {
        return;
      }
      this.loading.configureModule = true;
      this.error.configureModule = "";
      const data = {
        host: this.host,
        lets_encrypt: this.isLetsEncryptEnabled,
        nats_port: this.natsPort,
        org_name: this.orgName,
        org_country: this.orgCountry,
        user_domain: this.isSsoOn ? this.userDomain : "",
        access_group: this.isSsoOn ? this.accessGroup : "",
        mail_from: this.mailFrom,
        agents_domain: this.agentsDomain,
        rustdesk_enabled: this.isRustdeskEnabled,
      };
      if (this.isRustdeskEnabled) {
        data.rustdesk_port = this.rustdeskPort;
      }
      // Without a new password the backend keeps the current one
      if (this.isAdminPasswordActive) {
        data.admin_password = this.adminPassword;
      }
      const fail = (message) => {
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
        completed: this.configureModuleCompleted,
        validationFailed: this.configureModuleValidationFailed,
        aborted: fail,
        failed: fail,
      });
    },
    configureModuleCompleted() {
      this.loading.configureModule = false;
      this.adminPassword = "";
      this.isChangeAdminPassword = false;
      this.getConfiguration();
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.section-title {
  margin-top: $spacing-07;
  margin-bottom: $spacing-05;
}

.section-title:first-child {
  margin-top: 0;
}

.mg-bottom {
  margin-bottom: $spacing-06;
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

.rustdesk-key {
  font-family: monospace;
  word-break: break-all;
}

.locked-label {
  display: inline-block;
  min-width: 14rem;
  font-weight: 600;
}
</style>
