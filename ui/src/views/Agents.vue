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
        <h4>{{ $t("agents.computers_title") }}</h4>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <ComputerEnrollmentModal ref="enrollment" />
        <ComputerActionModal ref="action" @done="computerActionDone" />
        <cv-tile light>
          <NsInlineNotification
            v-if="!isConfigured && !loading.getConfiguration"
            kind="info"
            :description="$t('agents.not_configured')"
            :actionLabel="$t('agents.configure')"
            @action="goToAppPage(instanceName, 'settings')"
            :showCloseButton="false"
            class="wide"
          />
          <p class="intro">{{ $t("agents.computers_description") }}</p>
          <NsInlineNotification
            v-if="!agentsAvailable"
            kind="warning"
            :description="$t('agents.agents_unavailable')"
            :showCloseButton="false"
            class="wide"
          />
          <NsInlineNotification
            v-if="unknownAgents.length"
            kind="warning"
            :title="
              $tc('agents.unknown_agents_title', unknownAgents.length, {
                count: unknownAgents.length,
              })
            "
            :description="
              $t('agents.unknown_agents_description', {
                hostnames: unknownAgents.map((a) => a.hostname).join(', '),
              })
            "
            :showCloseButton="false"
            class="wide"
          />
          <div class="toolbar">
            <NsButton
              kind="primary"
              :icon="Add20"
              :disabled="!isConfigured || loading.getConfiguration"
              @click="showAddModal"
              >{{ $t("agents.add_computer") }}</NsButton
            >
            <NsButton
              kind="secondary"
              :icon="Restart20"
              :loading="loading.listComputers"
              :disabled="!isConfigured || loading.listComputers"
              @click="listComputers"
              >{{ $t("agents.refresh") }}</NsButton
            >
          </div>
          <NsDataTable
            :allRows="computers"
            class="computers-table"
            :columns="i18nTableColumns"
            :rawColumns="tableColumns"
            :sortable="true"
            :pageSizes="[10, 25, 50, 100]"
            :overflow-menu="true"
            isSearchable
            :searchPlaceholder="$t('agents.search_computers')"
            :searchClearLabel="core.$t('common.clear_search')"
            :noSearchResultsLabel="core.$t('common.no_search_results')"
            :noSearchResultsDescription="
              core.$t('common.no_search_results_description')
            "
            :isLoading="loading.getConfiguration || loading.listComputers"
            :skeletonRows="3"
            :isErrorShown="!!error.listComputers"
            :errorTitle="$t('action.list-computers')"
            :errorDescription="error.listComputers"
            :itemsPerPageLabel="core.$t('pagination.items_per_page')"
            :rangeOfTotalItemsLabel="core.$t('pagination.range_of_total_items')"
            :ofTotalPagesLabel="core.$t('pagination.of_total_pages')"
            :backwardText="core.$t('pagination.previous_page')"
            :forwardText="core.$t('pagination.next_page')"
            :pageNumberLabel="core.$t('pagination.page_number')"
            @updatePage="tablePage = $event"
          >
            <template slot="empty-state">
              <NsEmptyState :title="$t('agents.no_computers')">
                <template #description>
                  <div class="mg-bottom">
                    {{ $t("agents.no_computers_description") }}
                  </div>
                  <NsButton
                    v-if="isConfigured"
                    kind="primary"
                    :icon="Add20"
                    @click="showAddModal"
                    >{{ $t("agents.add_computer") }}</NsButton
                  >
                </template>
              </NsEmptyState>
            </template>
            <template slot="data">
              <cv-data-table-row
                v-for="row in tablePage"
                :key="row.id"
                :value="row.id"
              >
                <cv-data-table-cell class="break-word">
                  <div>{{ row.hostname }}</div>
                  <div v-if="row.description" class="secondary-text">
                    {{ row.description }}
                  </div>
                </cv-data-table-cell>
                <cv-data-table-cell>
                  <NsTag
                    :label="$t('agents.state_' + row.state)"
                    :kind="stateKind(row.state)"
                  />
                  <div class="secondary-text">{{ stateDetail(row) }}</div>
                </cv-data-table-cell>
                <cv-data-table-cell>
                  <template v-if="!agentsAvailable">{{
                    $t("agents.agent_unknown")
                  }}</template>
                  <template v-else-if="row.agent">
                    <div>{{ row.agent.os }} · {{ row.agent.status }}</div>
                    <div v-if="row.agent.last_contact" class="secondary-text">
                      {{
                        $t("agents.last_contact", {
                          date: formatDate(row.agent.last_contact),
                        })
                      }}
                    </div>
                  </template>
                  <template v-else>{{ $t("agents.agent_not_seen") }}</template>
                </cv-data-table-cell>
                <cv-data-table-cell class="table-overflow-menu-cell">
                  <cv-overflow-menu flip-menu class="table-overflow-menu">
                    <cv-overflow-menu-item
                      @click="$refs.action.show('reissue', row)"
                    >
                      <NsMenuItem
                        :icon="Reset20"
                        :label="$t('agents.reissue')"
                      />
                    </cv-overflow-menu-item>
                    <cv-overflow-menu-item
                      v-if="row.state === 'enrolled'"
                      danger
                      @click="$refs.action.show('revoke', row)"
                    >
                      <NsMenuItem
                        :icon="Locked20"
                        :label="$t('agents.revoke')"
                      />
                    </cv-overflow-menu-item>
                    <NsMenuDivider />
                    <cv-overflow-menu-item
                      danger
                      @click="$refs.action.show('remove', row)"
                    >
                      <NsMenuItem
                        :icon="TrashCan20"
                        :label="$t('agents.remove')"
                      />
                    </cv-overflow-menu-item>
                  </cv-overflow-menu>
                </cv-data-table-cell>
              </cv-data-table-row>
            </template>
          </NsDataTable>
        </cv-tile>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column class="page-subtitle">
        <h4>{{ $t("agents.rustdesk_title") }}</h4>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <cv-skeleton-text
            v-if="loading.getConfiguration"
            :paragraph="true"
            :line-count="3"
          />
          <template v-else>
            <p class="intro">{{ $t("agents.rustdesk_description") }}</p>
            <template v-if="!error.getConfiguration">
              <div v-if="rustdeskEnabled && rustdeskKey" class="locked-values">
                <div class="locked-value">
                  <span class="locked-label">{{
                    $t("agents.rustdesk_id_server")
                  }}</span>
                  <span>{{ host }}:{{ rustdeskPort }}</span>
                </div>
                <div class="locked-value">
                  <span class="locked-label">{{
                    $t("agents.rustdesk_relay_server")
                  }}</span>
                  <span>{{ host }}:{{ rustdeskPort + 1 }}</span>
                </div>
                <div class="locked-value">
                  <span class="locked-label">{{
                    $t("agents.rustdesk_key")
                  }}</span>
                  <span class="rustdesk-key">{{ rustdeskKey }}</span>
                </div>
              </div>
              <NsInlineNotification
                v-else-if="rustdeskEnabled"
                kind="info"
                :title="$t('agents.rustdesk_no_key_title')"
                :description="$t('agents.rustdesk_no_key_description')"
                :showCloseButton="false"
                class="wide"
              />
              <NsInlineNotification
                v-else
                kind="info"
                :title="$t('agents.rustdesk_off_title')"
                :description="$t('agents.rustdesk_off_description')"
                :actionLabel="$t('agents.go_to_settings')"
                @action="goToAppPage(instanceName, 'settings')"
                :showCloseButton="false"
                class="wide"
              />
            </template>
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
    <NsModal
      size="default"
      :visible="isShownAddModal"
      :primary-button-disabled="loading.addComputer"
      :isLoading="loading.addComputer"
      @modal-hidden="isShownAddModal = false"
      @primary-click="addComputer"
    >
      <template slot="title">{{ $t("agents.add_computer") }}</template>
      <template slot="content">
        <p class="mg-bottom">{{ $t("agents.add_description") }}</p>
        <cv-form @submit.prevent="addComputer">
          <NsTextInput
            v-model.trim="newHostname"
            :label="$t('agents.hostname')"
            :helper-text="$t('agents.hostname_helper')"
            placeholder="pc-accounting-01"
            :invalid-message="$t(error.hostname)"
            :disabled="loading.addComputer"
            class="mg-bottom"
            ref="hostname"
          />
          <NsTextInput
            v-model.trim="newDescription"
            :label="$t('agents.description')"
            :helper-text="$t('agents.description_helper')"
            :disabled="loading.addComputer"
            maxlength="128"
            class="mg-bottom"
            ref="description"
          />
          <NsInlineNotification
            v-if="error.addComputer"
            kind="error"
            :title="$t('action.add-computer')"
            :description="error.addComputer"
            :showCloseButton="false"
          />
        </cv-form>
      </template>
      <template slot="secondary-button">{{
        core.$t("common.cancel")
      }}</template>
      <template slot="primary-button">{{ $t("agents.add") }}</template>
    </NsModal>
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
import ModuleTask from "@/mixins/moduleTask";
import { createSealKey, openSealed } from "@/lib/seal";
import ComputerEnrollmentModal from "@/components/ComputerEnrollmentModal";
import ComputerActionModal from "@/components/ComputerActionModal";

// Same rule as the backend
const HOSTNAME_PATTERN =
  /^[A-Za-z0-9]([A-Za-z0-9-]{0,62})(\.[A-Za-z0-9]([A-Za-z0-9-]{0,62}))*$/;

export default {
  name: "Agents",
  components: { ComputerEnrollmentModal, ComputerActionModal },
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
      rustdeskEnabled: false,
      rustdeskPort: 0,
      rustdeskKey: "",
      computers: [],
      agentsAvailable: true,
      unknownAgents: [],
      tablePage: [],
      tableColumns: ["hostname", "state", "agent"],
      isShownAddModal: false,
      newHostname: "",
      newDescription: "",
      Devices32,
      Network_232,
      loading: {
        getConfiguration: false,
        listComputers: false,
        addComputer: false,
      },
      error: {
        getConfiguration: "",
        listComputers: "",
        addComputer: "",
        hostname: "",
      },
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
    i18nTableColumns() {
      return this.tableColumns.map((column) => this.$t("agents.col_" + column));
    },
  },
  created() {
    // One key pair for the page, ready before any click. Without WebCrypto (page not served
    // over HTTPS) it is null and the actions answer in plain text.
    this.sealKey = createSealKey().catch(() => null);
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
    goToConsole() {
      window.open(`https://${this.host}`, "_blank");
    },
    formatDate(seconds) {
      return new Date(seconds * 1000).toLocaleString();
    },
    stateKind(state) {
      return (
        { enrolled: "green", pending: "blue", revoked: "red" }[state] || "gray"
      );
    },
    stateDetail(row) {
      if (row.state === "pending") {
        return this.$t("agents.token_until", {
          date: this.formatDate(row.token_expires),
        });
      }
      if (row.state === "enrolled") {
        const since = this.$t("agents.enrolled_on", {
          date: this.formatDate(row.enrolled),
        });
        // New commands wait: the current certificate works until they are used
        return row.token_expires
          ? `${since} · ${this.$t("agents.token_until", {
              date: this.formatDate(row.token_expires),
            })}`
          : since;
      }
      if (row.state === "revoked") {
        return this.$t("agents.revoked_on", {
          date: this.formatDate(row.revoked),
        });
      }
      return this.$t("agents.expired_hint");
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
          this.rustdeskEnabled = config.rustdesk_enabled;
          this.rustdeskPort = config.rustdesk_port;
          this.rustdeskKey = config.rustdesk_key;
          this.loading.getConfiguration = false;
          if (this.isConfigured) {
            this.listComputers();
          }
        },
        aborted: fail,
        failed: fail,
      });
    },
    listComputers() {
      this.loading.listComputers = true;
      this.error.listComputers = "";
      const fail = (message) => {
        this.error.listComputers = message;
        this.loading.listComputers = false;
      };
      this.runModuleTask({
        action: "list-computers",
        completed: (output) => {
          this.computers = output.computers;
          this.agentsAvailable = output.agents_available;
          this.unknownAgents = output.unknown_agents;
          this.loading.listComputers = false;
        },
        aborted: fail,
        failed: fail,
      });
    },
    showAddModal() {
      this.newHostname = "";
      this.newDescription = "";
      this.error.hostname = "";
      this.error.addComputer = "";
      this.isShownAddModal = true;
      this.$nextTick(() => this.focusElement("hostname"));
    },
    async addComputer() {
      this.error.hostname = "";
      this.error.addComputer = "";
      if (!this.newHostname) {
        this.error.hostname = "common.required";
        this.focusElement("hostname");
        return;
      }
      if (!HOSTNAME_PATTERN.test(this.newHostname)) {
        this.error.hostname = "agents.hostname_format";
        this.focusElement("hostname");
        return;
      }
      this.loading.addComputer = true;
      const fail = (message) => {
        this.error.addComputer = message;
        this.loading.addComputer = false;
      };
      const data = {
        hostname: this.newHostname,
        description: this.newDescription,
      };
      const seal = await this.sealKey;
      if (seal) {
        data.public_key = seal.publicKey;
      }
      this.runModuleTask({
        action: "add-computer",
        data,
        title: this.$t("agents.adding_computer", {
          hostname: data.hostname,
        }),
        completed: async (sealed) => {
          // The computer exists whatever happens to its commands
          this.listComputers();
          let enrollment;
          try {
            enrollment = await openSealed(sealed, seal);
          } catch (e) {
            console.error("cannot read the add-computer output", e);
            fail(this.$t("error.generic_error"));
            return;
          }
          this.loading.addComputer = false;
          this.isShownAddModal = false;
          this.$refs.enrollment.show(enrollment);
        },
        validationFailed: (validationErrors) => {
          this.loading.addComputer = false;
          for (const e of validationErrors) {
            if (e.parameter === "hostname") {
              this.error.hostname = "agents." + e.error;
            } else {
              this.error.addComputer = this.$t("error.generic_error");
            }
          }
          this.focusElement("hostname");
        },
        aborted: fail,
        failed: fail,
      });
    },
    computerActionDone(enrollment) {
      this.listComputers();
      if (enrollment) {
        this.$refs.enrollment.show(enrollment);
      }
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.intro {
  margin-bottom: $spacing-05;
}

.mg-bottom {
  margin-bottom: $spacing-06;
}

.wide {
  max-width: none;
  margin-bottom: $spacing-05;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: $spacing-05;
  margin-bottom: $spacing-05;
}

// Two lines per cell: Carbon fixes the row height to one
.computers-table ::v-deep td {
  height: auto;
  padding-top: $spacing-03;
  padding-bottom: $spacing-03;
}

.locked-value {
  margin-bottom: $spacing-03;
}

.locked-label {
  display: inline-block;
  min-width: 14rem;
  margin-right: $spacing-05;
  font-weight: 600;
}

.rustdesk-key {
  font-family: monospace;
  word-break: break-all;
}

.secondary-text {
  margin-top: $spacing-02;
  font-size: 0.75rem;
  color: $text-02;
}
</style>
