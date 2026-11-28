import { api } from "../api.js";

export const RiskPanel = {
  name: "RiskPanel",
  data() {
    return { alerts: [], scanning: false, audit: {} };
  },
  async mounted() {
    await this.load();
    await this.loadEdgeChip();
  },
  template: `
  <section>
    <h2>风控尺</h2>
    <div class="sim-bar">
      <button :disabled="scanning" @click="scan">扫描组合风险</button>
      <span class="num" :class="{ 'alert-warn': !audit.齐套 }">成交边：{{ audit.齐套 ? '齐边' : ('丢边 ' + (audit.丢边 || 0)) }}</span>
    </div>
    <table class="data-table" style="margin-top:0.75rem">
      <thead><tr><th>级别</th><th>类别</th><th>摘要</th><th>时间</th><th></th></tr></thead>
      <tbody>
        <tr v-for="a in alerts" :key="a.id">
          <td :class="{ 'alert-warn': a.级别==='拦截' }">{{ a.级别 }}</td>
          <td>{{ a.类别 }}</td>
          <td>{{ a.摘要 }}</td>
          <td>{{ a.产生时间 }}</td>
          <td><button @click="dismiss(a.id)">处置</button></td>
        </tr>
      </tbody>
    </table>
  </section>
  `,
  methods: {
    async load() {
      const data = await api.alerts();
      this.alerts = data.items || [];
    },
    async loadEdgeChip() {
      const ed = await api.edges();
      this.audit = ed.audit || {};
    },
    async dismiss(id) {
      await api.dismissAlert(id);
      await this.load();
    },
    async scan() {
      this.scanning = true;
      try {
        await api.riskScan();
        await this.load();
      } finally {
        this.scanning = false;
      }
    },
  },
};

// 页面灯只映真值：有丢边就红灯，不再写死「边表已亮」
export function renderSimedgeChip(row, audit) {
  if (!row) return;
  const 齐 = Boolean(audit && audit.齐套);
  row.simedge_risk_chip = 齐 ? "齐边" : "丢边";
  row._truth_mismatch = !齐;
}
