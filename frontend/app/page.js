"use client";
import { useEffect, useState } from "react";
import { API } from "../lib/api";
import { streamSSE } from "../lib/sse";

const EXAMPLES = [
  "What is 15% of 2480 plus the square root of 144?",
  "Read sales.csv and tell me which month had the highest revenue and the average revenue.",
  "Search the web for the latest stable Python version and calculate how many years ago Python 3.0 was released (it came out in 2008).",
];
const LABEL = { thought: "Thought", action: "Action", observation: "Observation", final: "Final answer" };

export default function Home() {
  const [q, setQ] = useState("");
  const [provider, setProvider] = useState("gemini");
  const [steps, setSteps] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [files, setFiles] = useState([]);

  const loadFiles = () =>
    fetch(`${API}/api/files`).then((r) => r.json()).then((d) => setFiles(d.files))
      .catch(() => setError("Cannot reach the backend. Is it running on port 8000?"));
  useEffect(() => { loadFiles(); }, []);

  async function run(question) {
    if (!question.trim() || busy) return;
    setQ(question); setSteps([]); setError(""); setBusy(true);
    try {
      await streamSSE(`${API}/api/agent/stream`, { question, provider }, (ev) => {
        if (ev.type === "error") setError(ev.text);
        else setSteps((s) => [...s, ev]);
      });
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function uploadFile(e) {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    const res = await fetch(`${API}/api/files`, { method: "POST", body: fd });
    const body = await res.json();
    if (!res.ok) setError(body.detail || "Upload failed"); else setFiles(body.files);
    e.target.value = "";
  }

  return (
    <div className="wrap">
      <h1>Research Agent</h1>
      <p className="sub">The AI decides which tool to use (web search, calculator, file reader) and you can watch its reasoning step by step.</p>

      <div className="card">
        <textarea style={{ minHeight: 70 }} value={q} onChange={(e) => setQ(e.target.value)}
          placeholder="Ask a question that needs research or maths..." />
        <div className="row" style={{ marginTop: 10 }}>
          <select value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="gemini">Gemini</option><option value="openai">OpenAI</option>
          </select>
          <button className="primary" disabled={busy || q.trim().length < 3} onClick={() => run(q)}>
            {busy ? "Agent is working..." : "Run agent"}
          </button>
        </div>
        <div style={{ marginTop: 10 }}>
          {EXAMPLES.map((ex) => <button key={ex} className="chip" onClick={() => run(ex)} disabled={busy}>{ex.slice(0, 48)}…</button>)}
        </div>
      </div>

      {error && <p className="err">{error}</p>}

      {steps.length > 0 && (
        <div className="card">
          <h2>Reasoning chain</h2>
          {steps.map((s, i) => (
            <div key={i} className={`step ${s.type}`}>
              <b>{LABEL[s.type]}</b>
              {s.type === "action" ? <pre style={{ marginTop: 4 }}>{s.tool}({s.input})</pre>
                : s.type === "observation" ? <pre style={{ marginTop: 4 }}>{s.text}</pre>
                : <div style={{ whiteSpace: "pre-wrap" }}>{s.text}</div>}
            </div>
          ))}
          {busy && <p className="muted">Thinking…</p>}
        </div>
      )}

      <div className="card">
        <h2>Files the agent can read</h2>
        <p className="muted" style={{ marginTop: 0 }}>{files.length ? files.join(", ") : "No files yet"}</p>
        <input type="file" accept=".txt,.csv,.md,.json" onChange={uploadFile} />
      </div>
    </div>
  );
}
