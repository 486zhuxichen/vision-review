import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Aperture, ChartColumnBig, Check, ChevronDown, ClipboardCheck, Download, FileSpreadsheet,
  FileUp, History, Save, Table2, Upload, X
} from "lucide-react";
import { DeltaPanel, MethodLabel, MethodSelect, MetricsPanel, methodName, metrics, percent } from "./Comparison";
import "./style.css";

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("连接失败，请检查本地服务后重试。");
  }
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(error?.detail || "服务暂时无法处理请求，请稍后重试。");
  }
  return response.json();
}

function Dialog({ title, onClose, children, wide, busy = false }) {
  const dialog = useRef(null);
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  return <dialog ref={dialog} className={wide ? "wide" : ""} aria-label={title}
    onCancel={event => busy ? event.preventDefault() : onClose()}>
    <div className="panel-heading">
      <h2>{title}</h2>
      <button aria-label="关闭" className="icon-btn" disabled={busy} onClick={onClose}><X size={19} /></button>
    </div>
    {children}
  </dialog>;
}

function ImportDialog({ openDataset, onClose }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const input = useRef(null);
  async function upload(file) {
    setOver(false);
    if (!file || busy) return;
    if (file.size > 1024 * 1024) return setError("CSV 文件大小不能超过 1 MiB。");
    const form = new FormData();
    form.append("file", file);
    setError("");
    setBusy(true);
    try {
      const data = await request("/api/import", { method: "POST", body: form });
      openDataset(data);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }
  return <Dialog title="导入评测数据" onClose={onClose} busy={busy}>
    <button className={"drop" + (over ? " over" : "")} disabled={busy}
      onClick={() => input.current.click()}
      onDragOver={e => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={e => { e.preventDefault(); upload(e.dataTransfer.files[0]); }}>
      <FileUp size={32} />
      <strong>{busy ? "正在读取…" : "点击选择或拖入 CSV 文件"}</strong>
      <span>UTF-8 编码，最大 1 MiB</span>
    </button>
    <input ref={input} type="file" accept=".csv" hidden
      onChange={e => { upload(e.target.files[0]); e.target.value = ""; }} />
    {error && <p className="error" role="alert">{error}</p>}
    <p>每行记录一个方案在一个随机种子下的结果。各方案使用相同的种子集合，三项指标均填写 0 到 1 之间的小数。</p>
    <a href="/api/template" download><Download size={16} />下载示例 CSV</a>
  </Dialog>;
}

function Details({ dataset, onClose }) {
  const [page, setPage] = useState(0);
  const pages = Math.ceil(dataset.rows.length / 25);
  return <Dialog title="评测明细" onClose={onClose} wide>
    <div className="scroll"><table className="details">
      <thead><tr><th>随机种子</th><th>方案标识</th>{metrics.map(m => <th key={m.id}>{m.name}</th>)}</tr></thead>
      <tbody>{dataset.rows.slice(page * 25, page * 25 + 25).map(row =>
        <tr key={row.method + ":" + row.seed}><td>{row.seed}</td><td>{row.method}</td>
          {metrics.map(m => <td key={m.id}>{percent(row[m.id])}</td>)}
        </tr>)}</tbody>
    </table></div>
    {pages > 1 && <div className="pager">
      <button disabled={!page} onClick={() => setPage(page - 1)}>上一页</button>
      {page + 1} / {pages}
      <button disabled={page === pages - 1} onClick={() => setPage(page + 1)}>下一页</button>
    </div>}
  </Dialog>;
}

function ReviewForm({ dataset, onSaved, saving, setSaving }) {
  const [reason, setReason] = useState("");
  const [method, setMethod] = useState("");
  const [error, setError] = useState("");
  async function submit(e) {
    e.preventDefault();
    if (!reason.trim() || !method || saving) return;
    setSaving(true);
    setError("");
    try {
      const review = await request("/api/datasets/" + dataset.id + "/reviews", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ method, reason }),
      });
      setReason("");
      setMethod("");
      onSaved(review);
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }
  return <form className="panel review" onSubmit={submit}>
    <div className="panel-heading"><h2><ClipboardCheck />评审结论</h2></div>
    <fieldset disabled={saving}>
      <MethodSelect label="选用方案" methods={dataset.methods} value={method} onChange={setMethod} placeholder="请选择采用的方案" />
      <textarea aria-label="选型理由" maxLength={500} value={reason}
        placeholder="写下选择理由，例如对召回率和误报率的取舍…" onChange={e => setReason(e.target.value)} />
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions"><span className="muted">{reason.length} / 500</span>
        <button className="primary" disabled={!method || !reason.trim()}><Save size={16} />{saving ? "保存中…" : "保存评审"}</button>
      </div>
    </fieldset>
  </form>;
}

function HistoryPanel({ dataset, onBack }) {
  return <section className="panel history">
    <div className="panel-heading">
      <h2><History />历史结论</h2>
      <span className="muted">共 {dataset.reviews.length} 条</span>
    </div>
    {!dataset.reviews.length && <div className="empty">
      <ClipboardCheck size={32} /><p>这份数据还没有评审记录</p>
      <button className="secondary" onClick={onBack}>去对比方案</button>
    </div>}
    {dataset.reviews.map(review => <article key={review.id}>
      <div className="history-title">
        <MethodLabel method={review.method} index={dataset.methods.findIndex(m => m.method === review.method)} />
        <time>{new Date(review.created_at).toLocaleString("zh-CN", { hour12: false })}</time>
      </div>
      <p>{review.reason}</p>
    </article>)}
  </section>;
}

function App() {
  const [dataset, setDataset] = useState(null);
  const [options, setOptions] = useState([]);
  const [tab, setTab] = useState("compare");
  const [dialog, setDialog] = useState("");
  const [seed, setSeed] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);

  function openDataset(data) {
    setDataset(data);
    setOptions(list => [{ id: data.id, filename: data.filename }, ...list.filter(item => item.id !== data.id)]);
    localStorage.setItem("lastDataset", data.id);
    setDialog("");
    setSeed("");
    setTab("compare");
    setError("");
  }

  async function load(id) {
    setLoading(true);
    setError("");
    try {
      if (!id) {
        const list = await request("/api/datasets");
        setOptions(list);
        const saved = localStorage.getItem("lastDataset");
        id = list.find(item => item.id === saved)?.id || list[0]?.id;
      }
      openDataset(await request(id ? "/api/datasets/" + id : "/api/sample"));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 3500);
    return () => clearTimeout(timer);
  }, [notice]);

  function saved(review) {
    setDataset(current => ({ ...current, reviews: [review, ...current.reviews] }));
    setNotice("评审已保存");
    setTab("history");
  }

  const seeds = [...new Set(dataset?.rows.map(row => row.seed))].sort((a, b) => a - b);
  const visible = seed === "" ? dataset?.methods : dataset.rows.filter(row => String(row.seed) === seed);
  const locked = loading || saving;
  return <>
    <header><div className="wrap top">
      <div className="brand"><span><Aperture size={24} /></span>工业视觉验收台</div>
      <nav>
        <button aria-pressed={tab === "compare"} onClick={() => setTab("compare")}><ChartColumnBig />方案对比</button>
        <button aria-pressed={tab === "history"} onClick={() => setTab("history")}><History />评审记录</button>
      </nav>
      <div className="status"><i className={error ? "offline" : ""} />{error ? "连接异常" : loading ? "正在读取" : "本地运行"}</div>
    </div></header>
    <main className="wrap">
      {error && <p className="error" role="alert">{error} <button onClick={() => load()}>重新加载</button></p>}
      {!dataset && loading && <p className="empty">正在加载评测数据…</p>}
      {dataset && <>
        <div className="intro">
          <div>
            <h1>{tab === "compare" ? "检测方案对比" : "评审记录"}</h1>
            <div className="meta">
              <label className="file"><FileSpreadsheet size={16} />{dataset.filename}<ChevronDown size={14} />
                <select aria-label="切换评测数据" value={dataset.id} disabled={locked} onChange={e => load(e.target.value)}>
                  {options.map(item => <option key={item.id} value={item.id}>
                    {item.filename}{options.some(other => other.id !== item.id && other.filename === item.filename) && " · " + item.id.slice(0, 7)}
                  </option>)}
                </select>
              </label>
              <span>{dataset.methods.length} 个方案</span><i /><span>{seeds.length} 个随机种子</span><i /><span>{dataset.row_count} 条数据</span>
            </div>
          </div>
          <div className="actions">
            <button className="secondary" disabled={locked} onClick={() => setDialog("details")}><Table2 />查看明细</button>
            <button className="primary" disabled={locked} onClick={() => setDialog("import")}><Upload />导入 CSV</button>
          </div>
        </div>
        <div hidden={tab !== "compare"} key={dataset.id}>
          <MetricsPanel dataset={dataset} seeds={seeds} seed={seed} onSeed={setSeed} />
          <div className="bottom">
            <DeltaPanel methods={visible} seed={seed} />
            <ReviewForm dataset={dataset} onSaved={saved} saving={locked} setSaving={setSaving} />
          </div>
        </div>
        {tab === "history" && <HistoryPanel dataset={dataset} onBack={() => setTab("compare")} />}
        {dialog === "details" && <Details dataset={dataset} onClose={() => setDialog("")} />}
        {dialog === "import" && <ImportDialog onClose={() => setDialog("")}
          openDataset={data => { openDataset(data); setNotice("已载入 " + data.filename); }} />}
      </>}
    </main>
    {notice && <div role="status" className="toast"><Check size={17} />{notice}</div>}
  </>;
}

createRoot(document.getElementById("root")).render(<App />);
