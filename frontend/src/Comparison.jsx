import React, { useState } from "react";
import {
  ArrowDown, ArrowLeftRight, ArrowUp, ChartNoAxesColumn, ChevronDown, MoveRight,
  TrendingDown, TrendingUp, Trophy
} from "lucide-react";

const labels = new Map([
  ["raw_5x5_pooled", "原始热图合并"],
  ["fg_5x5_pooled", "前景热图合并"],
  ["fg_5x5_max_view", "前景最强视角"],
]);

const colors = ["#5675e6", "#0a9b8c", "#e99a3e", "#9464da", "#d26692", "#51899d"];
export const metrics = [
  { id: "recall", name: "总体召回率", higher: true },
  { id: "single_view_recall", name: "单视角缺陷召回率", higher: true },
  { id: "fpr", name: "误报率", higher: false },
];
export const percent = (value, decimals = 2) => (value * 100).toFixed(decimals) + "%";

export function methodName(method) {
  return labels.get(method) || method;
}

export function MethodLabel({ method, index }) {
  return <div className="method">
    <span className="swatch" style={{ background: colors[index % colors.length] }} />
    <div>
      <strong>{methodName(method)}</strong>
      {labels.has(method) && <code>{method}</code>}
    </div>
  </div>;
}

export function MethodSelect({ label, methods, value, onChange, placeholder }) {
  return <div className="select">
    <select aria-label={label} value={value} onChange={e => onChange(e.target.value)}>
      {placeholder && <option disabled value="">{placeholder}</option>}
      {methods.map(({ method }) =>
        <option key={method} value={method}>{methodName(method)}</option>
      )}
    </select>
    <ChevronDown size={15} />
  </div>;
}

export function MetricsPanel({ dataset, seeds, seed, onSeed }) {
  const [showValues, setShowValues] = useState(false);
  const runs = new Map(dataset.rows.filter(row => String(row.seed) === seed).map(row => [row.method, row]));
  const methods = seed === "" ? dataset.methods : dataset.methods.map(row => runs.get(row.method));
  const maxima = metrics.map(metric => Math.max(...methods.map(row => row[metric.id])));
  const best = metrics.map((metric, index) => metric.higher ? maxima[index] : Math.min(...methods.map(row => row[metric.id])));
  const fprScale = Math.min(100, Math.max(1, Math.ceil(maxima[2] * 100)));
  return <section className="panel overview">
    <div className="panel-heading">
      <h2><ChartNoAxesColumn />指标对比</h2>
      <div className="segmented" aria-label="显示方式">
        <button aria-pressed={!showValues} onClick={() => setShowValues(false)}>图表</button>
        <button aria-pressed={showValues} onClick={() => setShowValues(true)}>数值</button>
      </div>
    </div>
    <div className="scroll">
      <table className="comparison">
        <thead><tr>
          <th>检测方案</th>
          {metrics.map(({ id, name, higher }) => <th key={id}>
            <span className="column-label">{name}
              {higher ? <ArrowUp size={14} aria-label="越高越好" /> : <ArrowDown size={14} aria-label="越低越好" />}
            </span>
          </th>)}
        </tr></thead>
        <tbody>{methods.map((row, index) => <tr key={row.method}>
          <td><MethodLabel method={row.method} index={index} /></td>
          {metrics.map(({ id }, column) => {
            const value = row[id];
            const winner = value === best[column];
            const width = 100 * value / (id === "fpr" ? fprScale / 100 : 1);
            return <td key={id} data-title={metrics[column].name + (metrics[column].higher ? " ↑" : " ↓")}>
              <div className="cell">
                {!showValues && <div className="rail">
                  <div style={{ width: width + "%", background: colors[index % colors.length] }} />
                </div>}
                <span className={winner ? "best" : ""}>{percent(value)}</span>
                {winner && <Trophy className="trophy" size={15} aria-label="该指标最优" />}
              </div>
            </td>;
          })}
        </tr>)}</tbody>
      </table>
    </div>
    <div className="chart-foot">
      <span><Trophy size={14} className="trophy" />单项最优</span>
      {!showValues && <span>召回率量程 0–100%<i />误报率量程 0–{fprScale}%</span>}
      <label className="seed-select">统计范围
        <select value={seed} onChange={e => onSeed(e.target.value)}>
          <option value="">全部种子均值</option>
          {seeds.map(n => <option key={n} value={n}>种子 {n}</option>)}
        </select>
        <ChevronDown size={14} />
      </label>
    </div>
  </section>;
}

export function DeltaPanel({ methods, seed }) {
  const [base, setBase] = useState(methods.at(-2).method);
  const [target, setTarget] = useState(methods.at(-1).method);
  const a = methods.find(row => row.method === base);
  const b = methods.find(row => row.method === target);
  function swap() {
    setBase(target);
    setTarget(base);
  }
  return <section className="panel delta">
    <div className="panel-heading"><h2><ArrowLeftRight />方案差异</h2>
      <span className="muted">{seed === "" ? "全部种子均值" : "种子 " + seed}</span>
    </div>
    <div className="pair">
      <div><label>基准方案</label><MethodSelect label="基准方案" methods={methods} value={base}
        onChange={name => name === target ? swap() : setBase(name)} /></div>
      <button className="icon-btn" title="交换两个方案" aria-label="交换两个方案" onClick={swap}><ArrowLeftRight size={17} /></button>
      <div><label>对比方案</label><MethodSelect label="对比方案" methods={methods} value={target}
        onChange={name => name === base ? swap() : setTarget(name)} /></div>
    </div>
    <div className="deltas">
      {metrics.map(({ id, name, higher }) => {
        const delta = Number(((b[id] - a[id]) * 100).toFixed(2));
        const sign = delta > 0 ? "+" : delta < 0 ? "−" : "";
        const tone = delta === 0 ? "" : (delta > 0) === higher ? "gain" : "loss";
        return <div key={id}>
          <span>{name}</span>
          <strong className={tone}>{sign}{Math.abs(delta).toFixed(2)}
            {delta > 0 && <TrendingUp size={18} />}{delta < 0 && <TrendingDown size={18} />}
          </strong>
          <small>{percent(a[id], 3)} <MoveRight size={13} /> {percent(b[id], 3)}</small>
        </div>;
      })}
    </div>
    <p className="muted">用未舍入的对比方案指标减去基准值，差额保留两位小数，单位为百分点。</p>
  </section>;
}
