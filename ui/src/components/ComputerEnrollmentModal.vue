<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <NsModal size="large" :visible="isShown" @modal-hidden="hide">
    <template slot="title">{{
      $t("agents.enrollment_title", {
        hostname: enrollment ? enrollment.hostname : "",
      })
    }}</template>
    <template slot="content">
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
              hostname: enrollment.hostname,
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
        <p>
          {{ $t("agents.agent_version") }}:
          <code>{{ enrollment.agent_version }}</code>
        </p>
      </template>
    </template>
    <template slot="secondary-button">{{ core.$t("common.close") }}</template>
  </NsModal>
</template>

<script>
import { mapState } from "vuex";

export default {
  name: "ComputerEnrollmentModal",
  data() {
    return {
      isShown: false,
      enrollment: null,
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
    };
  },
  computed: {
    ...mapState(["core"]),
  },
  methods: {
    show(enrollment) {
      this.enrollment = enrollment;
      this.isShown = true;
    },
    hide() {
      // The commands hold the token: do not keep them in memory
      this.isShown = false;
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
