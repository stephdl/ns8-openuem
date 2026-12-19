<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <NsModal
    size="default"
    :kind="kind === 'reissue' ? 'default' : 'danger'"
    :visible="isShown"
    :primary-button-disabled="loading"
    :isLoading="loading"
    @modal-hidden="hide"
    @primary-click="run"
  >
    <template slot="title">{{
      $t(`agents.${kind}_title`, {
        hostname: computer ? computer.hostname : "",
      })
    }}</template>
    <template slot="content">
      <p class="mg-bottom">{{ $t(`agents.${kind}_description`) }}</p>
      <NsInlineNotification
        v-if="error"
        kind="error"
        :title="$t(`action.${kind}-computer`)"
        :description="error"
        :showCloseButton="false"
      />
    </template>
    <template slot="secondary-button">{{ core.$t("common.cancel") }}</template>
    <template slot="primary-button">{{ $t(`agents.${kind}`) }}</template>
  </NsModal>
</template>

<script>
import { mapState } from "vuex";
import { TaskService, UtilService } from "@nethserver/ns8-ui-lib";
import ModuleTask from "@/mixins/moduleTask";
import { createSealKey, openSealed } from "@/lib/seal";

// Runs revoke-computer, remove-computer or reissue-computer after a confirmation
export default {
  name: "ComputerActionModal",
  mixins: [TaskService, UtilService, ModuleTask],
  data() {
    return {
      isShown: false,
      kind: "revoke",
      computer: null,
      loading: false,
      error: "",
    };
  },
  computed: {
    ...mapState(["instanceName", "core"]),
  },
  created() {
    // Without WebCrypto (page not served over HTTPS) the key is null and the action answers in plain text
    this.sealKey = createSealKey().catch(() => null);
  },
  methods: {
    show(kind, computer) {
      this.kind = kind;
      this.computer = computer;
      this.error = "";
      this.isShown = true;
    },
    hide() {
      this.isShown = false;
      this.computer = null;
    },
    async run() {
      const kind = this.kind;
      const computer = this.computer;
      this.loading = true;
      this.error = "";
      const fail = (message) => {
        this.error = message;
        this.loading = false;
      };
      const data = { id: computer.id };
      const seal = kind === "reissue" ? await this.sealKey : null;
      if (seal) {
        data.public_key = seal.publicKey;
      }
      this.runModuleTask({
        action: `${kind}-computer`,
        data,
        title: this.$t(`agents.${kind}_task`, { hostname: computer.hostname }),
        isNotificationHidden: kind === "reissue",
        completed: async (output) => {
          let enrollment = null;
          if (kind === "reissue") {
            try {
              enrollment = await openSealed(output, seal);
            } catch (e) {
              console.error("cannot read the reissue-computer output", e);
              fail(this.$t("error.generic_error"));
              return;
            }
          }
          this.loading = false;
          this.hide();
          this.$emit("done", enrollment);
        },
        validationFailed: () => fail(this.$t("error.generic_error")),
        aborted: fail,
        failed: fail,
      });
    },
  },
};
</script>
