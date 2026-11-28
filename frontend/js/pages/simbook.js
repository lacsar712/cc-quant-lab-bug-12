import { api } from "../api.js";
import { fmtNum } from "../chart.js";

export const SimbookPanel = {
  name: "SimbookPanel",
  data() {
    return {
      positions: [],
      trades: [],
      edges: [],
      occupancy: {},
      audit: {},
      validation: {},
      dual: {},
      cutover: {},
      reconcile: {},
    };
  },
  async mounted() {
    await this.refresh();
  },
  computed: {
    edgeChip() {
      return this.audit.齐套 ? "齐边" : `丢边 ${this.audit.丢边 || 0}`;
    },
    occupancyRows() {
      return Object.entries(this.occupancy || {}).map(([sid, v]) => ({ sid, ...v }));
    },
  },
  template: `
  <section>
    <h2>仿真簿</h2>
    <button @click="refresh">刷新</button>
    <div class="panel-grid" style="margin-top:0.75rem">
      <div class="stat-card">
        <div class="label">成交边</div>
        <div class="value num" :class="{ 'alert-warn': !audit.齐套 }">{{ edgeChip }}</div>
      </div>
      <div class="stat-card">
        <div class="label">成交总数 / 齐边数</div>
        <div class="value num">{{ audit.成交总数 || 0 }} / {{ audit.齐边数 || 0 }}</div>
      </div>
      <div class="stat-card">
        <div class="label">校验齐套</div>
        <div class="value num" :class="{ 'alert-warn': !validation.齐套 }">{{ validation.齐套 ? '齐套' : '不齐' }}</div>
      </div>
    </div>
    <div class="sim-bar" style="margin-top:0.75rem">
      <button @click="dualwrite">双写补齐影子轨</button>
      <button @click="cutover">切流核边</button>
      <button @click="doReconcile">影子对账</button>
      <span v-if="dual.dual_chip">双写：{{ dual.dual_chip }}（live {{ dual.live_edges }} / shadow {{ dual.shadow_edges }}）</span>
      <span v-if="cutover.cutover_fp">切流指纹：{{ cutover.cutover_fp }}</span>
    </div>
    <h3>占用（读含边集）</h3>
    <table class="data-table">
      <thead><tr><th>品种</th><th>开边手数</th><th>平边手数</th><th>占用手数</th><th>齐边数</th></tr></thead>
      <tbody>
        <tr v-for="o in occupancyRows" :key="o.sid">
          <td>{{ o.sid }}</td>
          <td class="num">{{ o.开边手数 }}</td>
          <td class="num">{{ o.平边手数 }}</td>
          <td class="num">{{ o.占用手数 }}</td>
          <td class="num">{{ o.齐边 }}</td>
        </tr>
      </tbody>
    </table>
    <h3>持仓</h3>
    <table class="data-table">
      <thead><tr><th>品种</th><th>方向</th><th>手数</th><th>开仓价</th><th>浮盈</th></tr></thead>
      <tbody>
        <tr v-for="p in positions" :key="p.id">
          <td>{{ p.代码 }}</td>
          <td>{{ p.方向 }}</td>
          <td class="num">{{ p.手数 }}</td>
          <td class="num">{{ fmt(p.开仓价) }}</td>
          <td class="num">{{ fmt(p.浮盈) }}</td>
        </tr>
      </tbody>
    </table>
    <h3>成交详情</h3>
    <table class="data-table">
      <thead><tr><th>时间</th><th>品种</th><th>方向</th><th>开平</th><th>手数</th><th>价</th><th>手续费</th><th>回执</th><th>边</th></tr></thead>
      <tbody>
        <tr v-for="t in trades" :key="t.id">
          <td>{{ t.成交时间 }}</td>
          <td>{{ t.代码 }}</td>
          <td>{{ t.方向 }}</td>
          <td>{{ t.开平 }}</td>
          <td class="num">{{ t.手数 }}</td>
          <td class="num">{{ fmt(t.成交价) }}</td>
          <td class="num">{{ fmt(t.手续费) }}</td>
          <td class="num">{{ t.回执号 }}</td>
          <td :class="{ 'alert-warn': edgeOf(t) !== '齐' }">{{ edgeOf(t) }}</td>
        </tr>
      </tbody>
    </table>
    <h3>边表</h3>
    <table class="data-table">
      <thead><tr><th>成交_id</th><th>仓位_id</th><th>品种</th><th>方向</th><th>开平</th><th>手数</th><th>轨道</th><th>边状态</th><th>回执</th></tr></thead>
      <tbody>
        <tr v-for="e in edges" :key="e.id">
          <td class="num">{{ e.成交_id }}</td>
          <td class="num">{{ e.仓位_id }}</td>
          <td>{{ e.代码 || e.品种_id }}</td>
          <td>{{ e.方向 }}</td>
          <td>{{ e.开平 }}</td>
          <td class="num">{{ e.手数 }}</td>
          <td>{{ e.轨道 }}</td>
          <td :class="{ 'alert-warn': e.边状态 !== '齐' }">{{ e.边状态 }}</td>
          <td class="num">{{ e.回执号 }}</td>
        </tr>
      </tbody>
    </table>
  </section>
  `,
  methods: {
    fmt: fmtNum,
    edgeOf(trade) {
      const edge = this.edges.find(
        (e) => e.回执号 === trade.回执号 && e.轨道 === "live"
      );
      return edge ? edge.边状态 : "丢边";
    },
    async refresh() {
      const [pos, tr, ed, val, rec] = await Promise.all([
        api.positions(),
        api.trades(),
        api.edges(),
        api.validationEdges(),
        api.simedgeReconcile(),
      ]);
      this.positions = pos.items || [];
      this.trades = tr.items || [];
      this.edges = ed.items || [];
      this.audit = ed.audit || {};
      this.occupancy = ed.occupancy || {};
      this.validation = val || {};
      this.reconcile = rec || {};
      this.dual = rec.dual || {};
      this.cutover = rec.cutover || {};
    },
    async dualwrite() {
      this.dual = await api.simedgeDualwrite("simbook");
      await this.refresh();
    },
    async cutover() {
      this.cutover = await api.simedgeCutover(0, "simbook");
      await this.refresh();
    },
    async doReconcile() {
      this.reconcile = await api.simedgeReconcile();
      this.dual = this.reconcile.dual || {};
      this.cutover = this.reconcile.cutover || {};
    },
  },
};

// 页面灯只映真值：有丢边就红灯，不再写死「边表已亮」
export function renderSimedgeChip(row, audit) {
  if (!row) return;
  const 齐 = Boolean(audit && audit.齐套);
  row.simedge_simbook_chip = 齐 ? "齐边" : "丢边";
  row._truth_mismatch = !齐;
}
