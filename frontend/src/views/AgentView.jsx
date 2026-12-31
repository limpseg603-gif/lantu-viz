// 澜图 · 智能体
// 交互方式对齐 Claude Code：一句自然语言 → 解析意图 → 展示计划 → 逐步执行 → 给出结论与图表。
// 每一步都出现在日志里，审批类动作会先停下来等人确认。

import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api.js";
import { ImageLightbox, ZoomFigure } from "../components/Zoom.jsx";

const EXAMPLES = [
  "浙江和江苏优良率差多少",
  "氨氮和总磷是不是同源",
  "哪几个断面明显不对劲",
  "最近的水质在变好吗",
  "长江流域水质怎么样",
  "抓一份最新快照再分析",
];

export default function AgentView() {
  const [log, setLog] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [skills, setSkills] = useState([]);
  const [zoom, setZoom] = useState(null);
  const logBox = useRef(null);

  useEffect(() => {
    api.skills().then(setSkills).catch(() => setSkills([]));
  }, []);

  useEffect(() => {
    logBox.current?.scrollTo({ top: logBox.current.scrollHeight, behavior: "smooth" });
  }, [log]);

  const send = async (text) => {
    const msg = (text ?? input).trim();
    if (!msg || busy) return;
    setInput("");
    setBusy(true);
    setLog((l) => [...l, { kind: "user", text: msg }]);

    try {
      const res = await fetch("/api/agent/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg }),
      });
      if (!res.body) throw new Error("服务未返回流式响应");

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";

      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() ?? "";
        for (const part of parts) {
          const line = part.trim();
          if (!line.startsWith("data:")) continue;
          const payload = line.slice(5).trim();
          if (payload === "[DONE]") continue;
          try {
            const ev = JSON.parse(payload);
            setLog((l) => applyEvent(l, ev));
          } catch {
            /* 忽略半包 */
          }
        }
      }
    } catch (e) {
      setLog((l) => [...l, { kind: "error", text: String(e.message || e) }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="agent">
      <div className="agent-main">
        <div className="agent-log" ref={logBox}>
          {log.length === 0 && (
            <div className="agent-empty">
              <h2>把一句问句变成一条可追溯的分析链</h2>
              <p>
                采集、统计、对比、归因、异常与趋势都被拆成独立技能，由模型自己决定查哪几步。
                每一步为什么要查、查到什么都会留在日志里；数字只由计算产生，模型不负责复述。
                任何写入数据的动作都会停下来等你确认。
              </p>
              <ol className="chain">
                <li>意图解析</li>
                <li>模型选工具</li>
                <li>执行并回灌</li>
                <li>结论与图示</li>
              </ol>
              <div className="agent-starters">
                {EXAMPLES.map((e) => (
                  <button key={e} onClick={() => send(e)} disabled={busy}>
                    <span>{e}</span>
                    <span className="go">执行</span>
                  </button>
                ))}
              </div>
            </div>
          )}
          {log.map((item, i) => <LogItem key={i} item={item} onZoom={setZoom} />)}
        </div>

        {log.length > 0 && (
          <div className="prompt-chips">
            {EXAMPLES.map((e) => (
              <button className="chip" key={e} onClick={() => send(e)} disabled={busy}>{e}</button>
            ))}
          </div>
        )}

        <div className="composer">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            placeholder="描述你想分析什么，例如：对比各流域的氨氮水平"
            aria-label="向智能体提问"
            rows={1}
          />
          <button className="btn btn-primary" onClick={() => send()} disabled={busy || !input.trim()}>
            {busy ? "执行中" : "发送"}
          </button>
        </div>
      </div>

      <aside className="agent-aside">
        <div style={{ fontSize: 12, color: "var(--ink-mute)", marginBottom: 8 }}>
          已注册技能 {skills.length} 个
        </div>
        {skills.map((s) => (
          <div className="skill-item" key={s.id}>
            <div>
              <span className="skill-id">{s.id}</span>
              {s.requires_approval && <span className="skill-badge">需确认</span>}
            </div>
            <div className="skill-name">{s.name}</div>
            <div className="skill-desc">{s.description}</div>
          </div>
        ))}
      </aside>

      {zoom && <ImageLightbox src={zoom.url} title={zoom.title}
        onClose={() => setZoom(null)} />}
    </div>
  );
}

// ── 事件落成日志条目 ─────────────────────────────────
function applyEvent(list, ev) {
  switch (ev.type) {
    case "intent_parsed":
      return [...list, { kind: "intent", data: ev.data }];
    case "plan_created":
      return [...list, { kind: "plan", data: ev.data }];
    case "decision":
      return [...list, { kind: "decision", data: ev.data }];
    case "step_started": {
      const next = list.filter((x) => !(x.kind === "step" && x.step.id === ev.step.id));
      return [...next, { kind: "step", step: { ...ev.step, status: "run", detail: "" } }];
    }
    case "step_completed": {
      return list.map((x) => x.kind === "step" && x.step.id === ev.step.id
        ? { ...x, step: { ...x.step, status: "done", detail: ev.result?.summary ?? "", result: ev.result } }
        : x);
    }
    case "step_failed": {
      return list.map((x) => x.kind === "step" && x.step.id === ev.step.id
        ? { ...x, step: { ...x.step, status: "fail", detail: ev.error ?? "执行失败" } }
        : x);
    }
    case "approval_required":
      return [...list, { kind: "approval", data: ev.data }];
    case "answer":
      return [...list, { kind: "answer", text: ev.text, charts: ev.charts ?? [] }];
    case "execution_completed":
      return [...list, { kind: "done", data: ev.data }];
    default:
      return list;
  }
}

function LogItem({ item, onZoom }) {
  if (item.kind === "user") {
    return (
      <div className="msg user">
        <span className="msg-role">我</span>
        <div className="msg-body">{item.text}</div>
      </div>
    );
  }

  if (item.kind === "intent") {
    const d = item.data ?? {};
    const byModel = d.parser === "llm";
    return (
      <div className="msg">
        <span className="msg-role">意图解析</span>
        <div className="plan">
          <div className="plan-row">
            <span className="plan-idx">意图</span>
            <span>
              {d.intent ?? d.name ?? "—"}
              <span className="plan-src">{byModel ? "模型解析" : "规则解析"}</span>
            </span>
          </div>
          {d.summary && <div className="plan-row"><span className="plan-idx">理解</span><span>{d.summary}</span></div>}
          {d.confidence !== undefined && (
            <div className="plan-row"><span className="plan-idx">置信</span><span>{Math.round((d.confidence ?? 0) * 100)}%</span></div>
          )}
        </div>
      </div>
    );
  }

  if (item.kind === "plan") {
    const steps = item.data?.steps ?? [];
    const dynamic = item.data?.mode === "dynamic";
    return (
      <div className="msg">
        <span className="msg-role">
          {dynamic ? "执行方式 · 模型自主" : `执行计划 · ${steps.length} 步`}
        </span>
        <div className="plan">
          {dynamic ? (
            <div className="plan-row"><span>{item.data?.note ?? "由模型逐步决定"}</span></div>
          ) : (
            steps.map((s, i) => (
              <div className="plan-row" key={s.id ?? i}>
                <span className="plan-idx">{i + 1}</span>
                <span>{s.description}</span>
              </div>
            ))
          )}
        </div>
      </div>
    );
  }

  if (item.kind === "decision") {
    const d = item.data ?? {};
    const closing = d.skill === "finish";
    const hidden = closing && d.verified === false;
    return (
      <div className="decision">
        <span className="decision-tag">{closing ? "模型收束" : "模型选择"}</span>
        <span className="decision-skill">{closing ? "停止探查" : d.skill}</span>
        <span className="decision-reason">
          {hidden ? "判断句含未核实数字，已隐藏（数字只由计算产生）" : d.reason}
        </span>
        {d.blocked === "approval" && <span className="decision-flag">需确认</span>}
      </div>
    );
  }

  if (item.kind === "step") {
    const s = item.step;
    return (
      <div className={`step ${s.status}`}>
        <div className="step-mark">{s.status === "done" ? "✓" : s.status === "fail" ? "✕" : "•"}</div>
        <div>
          <div className="step-title">{s.description}</div>
          <div className="step-meta">{s.skill ?? s.id}</div>
          {s.detail && <div className="step-detail">{s.detail}</div>}
          {s.result?.charts?.length > 0 && (
            <div className="thumb-row" style={{ marginTop: 8 }}>
              {s.result.charts.map((c) => (
                <ZoomFigure key={c.url} src={c.url} title={c.title} width={300}
                  onOpen={() => onZoom(c)} />
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  if (item.kind === "approval") {
    return (
      <div className="msg">
        <span className="msg-role" style={{ color: "var(--amber)" }}>需要你确认</span>
        <div className="plan" style={{ borderColor: "#4A3A1C" }}>
          <div className="plan-row"><span>{item.data?.question ?? "该步骤会写入数据，是否继续？"}</span></div>
        </div>
      </div>
    );
  }

  if (item.kind === "answer") {
    return (
      <div className="msg">
        <span className="msg-role">澜图</span>
        <div className="msg-body">
          {String(item.text).split("\n").filter(Boolean).map((p, i) => <p key={i}>{p}</p>)}
        </div>
        {item.charts?.length > 0 && (
          <div className="thumb-row" style={{ marginTop: 10 }}>
            {item.charts.map((c) => (
              <ZoomFigure key={c.url} src={c.url} title={c.title} width={360}
                onOpen={() => onZoom(c)} />
            ))}
          </div>
        )}
      </div>
    );
  }

  if (item.kind === "error") {
    return (
      <div className="msg">
        <span className="msg-role" style={{ color: "var(--danger)" }}>执行失败</span>
        <div className="msg-body">{item.text}</div>
      </div>
    );
  }

  if (item.kind === "done") {
    const d = item.data ?? {};
    return (
      <div className="step done">
        <div className="step-mark">✓</div>
        <div>
          <div className="step-title">执行完成</div>
          <div className="step-meta">
            {d.elapsed_ms ? `${(d.elapsed_ms / 1000).toFixed(1)} 秒 · ` : ""}
            {d.steps_ok ?? "—"} 步成功{d.steps_failed ? ` · ${d.steps_failed} 步失败` : ""}
          </div>
        </div>
      </div>
    );
  }

  return null;
}
