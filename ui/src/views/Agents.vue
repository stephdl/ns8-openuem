<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("agents.title") }}</h2>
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
        <div
          class="card-grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 3xl:grid-cols-4"
        >
          <NsInfoCard
            light
            :title="String(agentsCount)"
            :description="$tc('agents.agents_enrolled', agentsCount)"
            :icon="Devices32"
            :loading="loading.getConfiguration"
            class="min-height-card"
          >
            <template slot="content">
              <div class="card-rows">
                <div class="card-row">
                  <NsButton
                    v-if="isConfigured"
                    kind="ghost"
                    :icon="Launch20"
                    @click="goToConsole"
                  >
                    {{ $t("agents.open_console") }}
                  </NsButton>
                  <NsButton
                    v-else
                    kind="ghost"
                    :icon="ArrowRight20"
                    :disabled="loading.getConfiguration"
                    @click="goToAppPage(instanceName, 'settings')"
                  >
                    {{ $t("agents.configure") }}
                  </NsButton>
                </div>
              </div>
            </template>
          </NsInfoCard>
          <NsInfoCard
            light
            :title="natsAddress || '-'"
            :description="$t('agents.nats_address')"
            :icon="Network_232"
            :loading="loading.getConfiguration"
            class="min-height-card"
          />
        </div>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column class="page-subtitle">
        <h4>{{ $t("agents.install_title") }}</h4>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <NsInlineNotification
            v-if="!isConfigured && !loading.getConfiguration"
            kind="info"
            :description="$t('agents.not_configured')"
            :showCloseButton="false"
            class="wide"
          />
          <p class="intro">{{ $t("agents.install_description") }}</p>
          <NsButton
            v-if="!enrollment"
            kind="secondary"
            :icon="View20"
            :loading="loading.getEnrollment"
            :disabled="!isConfigured || loading.getConfiguration"
            @click="showEnrollment"
          >
            {{ $t("agents.show_commands") }}
          </NsButton>
          <NsInlineNotification
            v-if="error.getEnrollment"
            kind="error"
            :title="$t('action.create-agent-enrollment')"
            :description="error.getEnrollment"
            :showCloseButton="false"
            class="wide"
          />
          <template v-if="enrollment">
            <NsInlineNotification
              kind="warning"
              :title="$t('agents.secret_title')"
              :description="$t('agents.secret_description')"
              :showCloseButton="false"
              class="wide"
            />
            <p class="intro">
              {{
                $t("agents.token_validity", {
                  uses: enrollment.max_uses,
                  date: new Date(enrollment.expires * 1000).toLocaleString(),
                })
              }}
            </p>
            <NsTabs
              :container="false"
              :aria-label="$t('agents.script_tabs')"
              class="enrollment-tabs"
            >
              <cv-tab
                v-for="(tab, index) in scriptTabs"
                :key="tab.id"
                :id="tab.id"
                :label="$t(tab.label)"
                :selected="index === 0"
              >
                <p class="tab-description">{{ $t(tab.description) }}</p>
                <p class="tab-description">{{ $t(tab.run_as) }}</p>
                <NsCodeSnippet
                  :copyTooltip="$t('agents.copy')"
                  :copyFeedback="$t('agents.copied')"
                  :feedbackAriaLabel="$t('agents.copied')"
                  :expanded="true"
                  :hideExpandButton="true"
                  :wrapText="true"
                  >{{ enrollment[tab.script] }}</NsCodeSnippet
                >
              </cv-tab>
            </NsTabs>
            <p class="intro">
              {{ $t("agents.agent_version") }}:
              <code>{{ enrollment.agent_version }}</code>
            </p>
            <NsButton kind="tertiary" :icon="ViewOff20" @click="hideEnrollment">
              {{ $t("agents.hide_commands") }}
            </NsButton>
          </template>
        </cv-tile>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column class="page-subtitle">
        <h4>{{ $t("agents.remote_title") }}</h4>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <p class="intro">{{ $t("agents.remote_admit") }}</p>
          <p class="intro">{{ $t("agents.remote_browser") }}</p>
          <cv-link
            v-if="isConfigured"
            :href="`https://${host}/enroll/ca.cer`"
            target="_blank"
            >{{ $t("agents.download_ca") }}</cv-link
          >
        </cv-tile>
      </cv-column>
    </cv-row>
  </cv-grid>
</template>

<script>
import { mapState } from "vuex";
import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";
import Devices32 from "@carbon/icons-vue/es/devices/32";
import Network_232 from "@carbon/icons-vue/es/network--2/32";
import View20 from "@carbon/icons-vue/es/view/20";
import ViewOff20 from "@carbon/icons-vue/es/view--off/20";
import ModuleTask from "@/mixins/moduleTask";

export default {
  name: "Agents",
  mixins: [
    TaskService,
    IconService,
    UtilService,
    QueryParamService,
    PageTitleService,
    ModuleTask,
  ],
  pageTitle() {
    return this.$t("agents.title") + " - " + this.appName;
  },
  data() {
    return {
      q: {
        page: "agents",
      },
      urlCheckInterval: null,
      host: "",
      natsPort: 0,
      agentsCount: 0,
      enrollment: null,
      Devices32,
      Network_232,
      View20,
      ViewOff20,
      scriptTabs: [
        {
          id: "tab-linux",
          label: "agents.tab_linux",
          script: "shell",
          description: "agents.linux_description",
          run_as: "agents.linux_run_as",
        },
        {
          id: "tab-windows",
          label: "agents.tab_windows",
          script: "powershell",
          description: "agents.windows_description",
          run_as: "agents.windows_run_as",
        },
      ],
      loading: { getConfiguration: false, getEnrollment: false },
      error: { getConfiguration: "", getEnrollment: "" },
    };
  },
  computed: {
    ...mapState(["instanceName", "core", "appName"]),
    isConfigured() {
      return this.host !== "";
    },
    natsAddress() {
      return this.host ? `${this.host}:${this.natsPort}` : "";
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
    // The commands hold a secret: do not keep them in memory
    this.enrollment = null;
    next();
  },
  methods: {
    goToConsole() {
      window.open(`https://${this.host}`, "_blank");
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
        completed: (config) => {
          this.host = config.host;
          this.natsPort = config.nats_port;
          this.agentsCount = config.agents_count;
          this.loading.getConfiguration = false;
        },
        aborted: fail,
        failed: fail,
      });
    },
    showEnrollment() {
      this.loading.getEnrollment = true;
      this.error.getEnrollment = "";
      const fail = (message) => {
        this.error.getEnrollment = message;
        this.loading.getEnrollment = false;
      };
      this.runModuleTask({
        action: "create-agent-enrollment",
        completed: (output) => {
          this.enrollment = output;
          this.loading.getEnrollment = false;
        },
        aborted: fail,
        failed: fail,
      });
    },
    hideEnrollment() {
      this.enrollment = null;
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.intro {
  margin-bottom: $spacing-05;
}

.wide {
  max-width: none;
  margin-bottom: $spacing-05;
}

.enrollment-tabs {
  margin-top: $spacing-05;
  margin-bottom: $spacing-05;
}

.enrollment-tabs ::v-deep .bx--snippet {
  max-width: none;
}

.enrollment-tabs ::v-deep .bx--tabs__nav-item {
  max-width: none;
}

.tab-description {
  margin-bottom: $spacing-03;
}
</style>
