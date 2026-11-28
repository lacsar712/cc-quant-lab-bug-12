import { fmtNum } from "../chart.js";

export const OverviewPanel = {
  name: "OverviewPanel",
  props: {
    overview: { type: Object, default: () => ({}) },
    activity: { type: Array, default: () => [] },
  },
  template: `
  <section>
    <h2>研究总览</h2>
    <div class="panel-grid">
      <div class="stat-card" v-for="(v,k) in overview.counts || {}" :key="k">
        <div class="label">{{ k }}</div>
        <div class="value num">{{ v }}</div>
      </div>
      <div class="stat-card">
        <div class="label">未处置告警</div>
        <div class="value num" :class="{ 'alert-warn': overview.open_alerts > 0 }">{{ overview.open_alerts || 0 }}</div>
      </div>
      <div class="stat-card">
        <div class="label">收盘权益</div>
        <div class="value num">{{ fmt(overview.pnl && overview.pnl.equity) }}</div>
      </div>
      <div class="stat-card">
        <div class="label">成交边</div>
        <div class="value num" :class="{ 'alert-warn': !edgeChip.齐 }">{{ edgeChip.文本 }}</div>
      </div>
    </div>
    <h3 style="margin-top:1rem">主链进度</h3>
    <ol>
      <li v-for="step in overview.main_chain || []" :key="step">{{ step }}</li>
    </ol>
    <h3>最近活动</h3>
    <table class="data-table">
      <thead><tr><th>类型</th><th>标记</th><th>时刻</th><th>状态</th></tr></thead>
      <tbody>
        <tr v-for="(row,i) in activity" :key="i">
          <td>{{ row.类型 }}</td>
          <td class="num">{{ row.标记 }}</td>
          <td>{{ row.时刻 }}</td>
          <td>{{ row.状态 }}</td>
        </tr>
      </tbody>
    </table>
  </section>
  `,
  methods: { fmt: fmtNum },
  computed: {
    edgeChip() {
      const audit = this.overview.simedge_audit || {};
      const 齐 = Boolean(audit.齐套);
      return {
        齐,
        文本: 齐 ? "齐边" : `丢边 ${audit.丢边 || 0}`,
      };
    },
  },
};

// 页面灯只映真值：有丢边就红灯，不再写死「边表已亮」
export function renderSimedgeChip(row, audit) {
  if (!row) return;
  const 齐 = Boolean(audit && audit.齐套);
  row.simedge_overview_chip = 齐 ? "齐边" : "丢边";
  row._truth_mismatch = !齐;
}
