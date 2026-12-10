import html
import time
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from common import fmt_usd, get_conn, page_header, parse_agent_response, stream_agent

R2R_AGENT = "CFO_AGENTIC_DM.R2R.R2R_CLOSE_AGENT"
R2R = "CFO_AGENTIC_DM.R2R"

# The six finance-close roles from the R2R_CLOSE_AGENT orchestration instructions.
# Discover, Lineage and Monitoring scan independently and run in parallel; the rest run in sequence.
STAGES = {
    "discover": ("Discover", "🔎", "Prioritise accounts"),
    "lineage": ("Lineage", "🧬", "Trace source → TB"),
    "monitoring": ("Monitoring", "📡", "Bank vs GL breaks"),
    "root_cause": ("Root cause", "🩺", "Classify breaks"),
    "resolution": ("Resolution", "🛠️", "Propose JEs"),
    "escalation": ("Escalation", "⚖️", "Route approvals"),
}
PARALLEL = ["discover", "lineage", "monitoring"]
SEQUENTIAL = ["root_cause", "resolution", "escalation"]

QUERIES = {
    "discover": f"SELECT ACCOUNT_NAME, RECON_PRIORITY, RISK_SCORE, ENDING_BALANCE FROM {R2R}.ACCOUNT_RECON_PRIORITY ORDER BY RECON_PRIORITY",
    "lineage": f"SELECT SOURCE_SYSTEM, TARGET_SYSTEM, COUNT(*) FROM {R2R}.TRANSACTION_LINEAGE GROUP BY 1, 2",
    "monitoring": f"""SELECT (SELECT COUNT(*) FROM {R2R}.BANK_STATEMENTS), (SELECT COUNT(*) FROM {R2R}.GL_TRANSACTIONS),
        (SELECT COUNT(*) FROM {R2R}.RECON_BREAKS), (SELECT COALESCE(SUM(ABS(AMOUNT)), 0) FROM {R2R}.RECON_BREAKS),
        (SELECT COUNT(*) FROM {R2R}.RECON_BREAKS WHERE ABS(AMOUNT) >= 10000)""",
    "root_cause": f"SELECT ROOT_CAUSE, COUNT(*), SUM(ABS(AMOUNT)) FROM {R2R}.ROOT_CAUSE_ANALYSIS GROUP BY 1 ORDER BY 2 DESC",
    "resolution": f"SELECT COUNT(*), COALESCE(SUM(AMOUNT), 0), COUNT(DISTINCT BREAK_ID) FROM {R2R}.PROPOSED_JE",
    "escalation": f"SELECT APPROVAL_ROUTE, COUNT(*), SUM(AMOUNT) FROM {R2R}.JE_APPROVAL_ROUTING GROUP BY 1 ORDER BY 3",
}


def summarise(key: str, rows: list) -> tuple[str, list[str]]:
    """Turn a stage's query rows into (headline metric, journey steps)."""
    if key == "discover":
        top = rows[0] if rows else None
        steps = [f"Scanned {len(rows)} GL accounts", "Scored risk × balance → recon priority"]
        if top:
            steps.append(f"Top priority: {top[0]} (score {top[2]})")
        return f"{len(rows)} accounts", steps
    if key == "lineage":
        hops = {r[0]: (r[1], r[2]) for r in rows}
        # Walk the chain from the system that is never a target (e.g. BANK → SUBLEDGER → GL → TB).
        start = next((s for s in hops if s not in {t for t, _ in hops.values()}), None)
        chain, node = [], start
        while node and node not in chain:
            chain.append(node)
            node = hops.get(node, (None,))[0]
        paths = sum(int(c) for _, c in hops.values())
        return f"{paths} hops", [f"Mapped {len(hops)} system links", " → ".join(chain) or "No lineage found", "Balances traced to trial balance"]
    if key == "monitoring":
        bank, gl, breaks, amt, material = rows[0]
        return f"{breaks} breaks", [f"Matched {bank} bank vs {gl} GL txns", f"Detected {breaks} breaks ({fmt_usd(float(amt))})", f"{material} above $10K materiality"]
    if key == "root_cause":
        total = sum(int(r[1]) for r in rows)
        return f"{total} classified", [f"{r[0]}: {r[1]} ({fmt_usd(float(r[2]))})" for r in rows]
    if key == "resolution":
        n, amt, br = rows[0]
        return f"{n} JEs", [f"Drafted {n} adjusting entries", f"Covering {br} breaks", f"Total {fmt_usd(float(amt))}"]
    total = sum(int(r[1]) for r in rows)
    return f"{total} routed", [f"{r[0]}: {r[1]} JE(s) · {fmt_usd(float(r[2]))}" for r in rows]


def run_query(raw, sql: str) -> list:
    # Each thread uses its own cursor on the shared connector connection.
    with raw.cursor() as cur:
        return cur.execute(sql).fetchall()


page_header(
    "Financial close · Cortex agent",
    "R2R copilot",
    "Ask about reconciliation breaks, root causes, adjustment entries and balance lineage.",
)

if "r2r_messages" not in st.session_state:
    st.session_state.r2r_messages = []


class Pipeline:
    """Live end-to-end view of an R2R run: parallel scan lanes, then the sequential agent chain."""

    def __init__(self, query: str = ""):
        self.query = query
        self.state = {k: "idle" for k in STAGES}
        self.metric: dict[str, str] = {}
        self.steps: dict[str, list[str]] = {}
        self.status = "Idle"
        self.feed: list[tuple[str, str, str]] = []
        self.start = time.time()
        self.elapsed = 0.0
        self.tool_calls = 0
        self.slot = None
        self.shown: dict[str, int] = {}  # steps revealed so far per stage (demo pacing); missing = all
        self.paced = False

    def log(self, key: str, msg: str) -> None:
        self.feed.append((f"{time.time() - self.start:5.1f}s", STAGES[key][0], msg))

    def set(self, key: str, state: str, msg: str | None = None) -> None:
        self.state[key] = state
        if msg:
            self.log(key, msg)
        self.render()

    def apply(self, key: str, rows: list) -> None:
        self.metric[key], self.steps[key] = summarise(key, rows)

    def active_seq(self) -> str | None:
        return next((k for k in SEQUENTIAL if self.state[k] == "active"), None)

    def move_to(self, key: str, msg: str) -> None:
        """Complete earlier sequential stages and make `key` the active one."""
        idx = SEQUENTIAL.index(key)
        for k in SEQUENTIAL[:idx]:
            self.state[k] = "done"
        if self.state[key] != "active":
            self.state[key] = "active"
        self.log(key, msg)
        self.render()

    def on_event(self, event: str, data: dict) -> None:
        if not isinstance(data, dict):
            return
        cur = self.active_seq() or "root_cause"
        if event == "response.status" and data.get("message"):
            self.log(cur, data["message"])
            self.render()
        elif event == "response.tool_use":
            self.tool_calls += 1
            inp = data.get("input") or {}
            detail = inp.get("query") or inp.get("question") or ""
            self.log(cur, f"Calling {data.get('name', 'tool')}" + (f": {detail[:100]}" if detail else ""))
            self.render()
        elif event == "response.tool_result":
            self.log(cur, f"{data.get('name', 'tool')} returned ({data.get('status', 'done')})")
            self.render()
        elif event == "response.text.delta" and self.state["resolution"] == "idle":
            self.move_to("resolution", "Drafting resolution in the answer")
        elif event == "response" and not self.paced:
            self.move_to("escalation", "Applying approval thresholds")

    def reveal(self, key: str, pause: float) -> None:
        """Demo pacing: show a stage's steps one at a time, logging each to the feed."""
        steps = self.steps.get(key, [])
        self.shown[key] = 0
        self.render()
        for i, step in enumerate(steps, 1):
            time.sleep(pause)
            self.shown[key] = i
            self.log(key, step)
            self.render()
        self.shown.pop(key, None)

    def finish(self, error: bool = False) -> None:
        self.elapsed = time.time() - self.start
        if error:
            self.state[self.active_seq() or "root_cause"] = "error"
            self.status = "Error"
        else:
            self.state = {k: "done" for k in STAGES}
            self.status = "Complete"
            self.log("escalation", "Run complete")
        self.render()

    # ---------- rendering ----------
    def card(self, key: str) -> str:
        name, ico, desc = STAGES[key]
        s = self.state[key]
        badge = {"done": "✓ Done", "active": "● Working", "error": "✕ Error", "idle": "Waiting"}[s]
        metric = (
            f'<div class="m">{html.escape(self.metric[key])}</div>'
            if key in self.metric and s != "idle" and self.shown.get(key) != 0
            else ""
        )
        steps = ""
        visible = self.steps.get(key, [])[: self.shown.get(key, len(self.steps.get(key, [])))]
        if s in ("active", "done", "error") and visible:
            steps = "".join(f'<li>{html.escape(x)}</li>' for x in visible)
            if s == "active" and len(visible) < len(self.steps[key]):
                steps += '<li class="wip">Processing…</li>'
            steps = f"<ul>{steps}</ul>"
        elif s == "active":
            steps = '<ul><li class="wip">Processing…</li></ul>'
        return (
            f'<div class="card {s}"><div class="top"><span class="ico">{ico}</span>'
            f'<span class="nm">{name} agent</span><span class="bd">{badge}</span></div>'
            f'<div class="ds">{desc}</div>{metric}{steps}</div>'
        )

    def arrow(self, src_states: list[str]) -> str:
        if all(s == "done" for s in src_states):
            cls = "on"
        elif any(s == "active" for s in src_states):
            cls = "flow"
        else:
            cls = "off"
        return f'<div class="arr {cls}"></div>'

    def render(self) -> None:
        if self.slot is None:
            return
        elapsed = self.elapsed if self.status in ("Complete", "Error") else (time.time() - self.start if self.feed else 0)
        lanes = "".join(
            f'<div class="lane">{self.card(k)}{self.arrow([self.state[k]])}</div>' for k in PARALLEL
        )
        par_states = [self.state[k] for k in PARALLEL]
        merge = "on" if all(s == "done" for s in par_states) else "off"
        chain = self.arrow(par_states)
        for i, k in enumerate(SEQUENTIAL):
            chain += self.card(k)
            if i < len(SEQUENTIAL) - 1:
                chain += self.arrow([self.state[k]])
        feed = "".join(
            f'<div class="row"><span class="t">{t}</span><span class="s">{html.escape(s)}</span>{html.escape(m)}</div>'
            for t, s, m in self.feed[-6:]
        )
        q = f'<div class="q">“{html.escape(self.query[:160])}”</div>' if self.query else ""
        body = (
            f'<div class="r2r"><div class="hd"><b>Agent pipeline</b>'
            f'<span class="pill {self.status.lower()}">{self.status}</span>'
            f'<span class="meta">{self.tool_calls} tool call(s) · {elapsed:.1f}s</span></div>{q}'
            f'<div class="flow"><div class="par"><div class="pl">Parallel scan</div>{lanes}</div>'
            f'<div class="merge {merge}"></div>{chain}</div>'
            + (f'<div class="feed">{feed}</div>' if feed else "")
            + "</div>"
        )
        self.slot.html(CSS + body)


CSS = """<style>
.r2r{font-family:inherit;border:1px solid rgba(128,128,128,.25);border-radius:12px;padding:14px 16px}
.r2r .hd{display:flex;gap:10px;align-items:center;margin-bottom:4px}
.r2r .meta{margin-left:auto;opacity:.6;font-size:.8rem}
.r2r .pill{font-size:.72rem;padding:2px 10px;border-radius:999px;background:#8882}
.r2r .pill.processing{background:#1f6feb22;color:#1f6feb}.r2r .pill.complete{background:#2ea04322;color:#2ea043}
.r2r .pill.error{background:#d2992222;color:#d29922}
.r2r .q{font-size:.85rem;opacity:.75;margin-bottom:10px;font-style:italic}
.r2r .flow{display:flex;align-items:center}
.r2r .par{flex:1.25;border:1px dashed #1f6feb55;border-radius:10px;padding:18px 0 6px 8px;position:relative;display:flex;flex-direction:column;gap:6px}
.r2r .pl{position:absolute;top:2px;left:10px;font-size:.66rem;letter-spacing:.06em;text-transform:uppercase;color:#1f6feb}
.r2r .lane{display:flex;align-items:center}
.r2r .lane .card{flex:1}
.r2r .merge{width:0;align-self:stretch;margin:22px 0 10px;border-left:2px dashed #8887}
.r2r .merge.on{border-left:2px solid #2ea043}
.r2r .flow>.card{flex:1;min-width:140px}
.r2r .card{min-width:0;border-radius:10px;padding:7px 9px;border:1px solid #8883;font-size:.75rem;transition:all .3s}
.r2r .top{display:flex;align-items:center;gap:5px}.r2r .ico{font-size:1rem}
.r2r .nm{font-weight:600;font-size:.8rem;white-space:nowrap}.r2r .bd{margin-left:auto;font-size:.65rem;white-space:nowrap}
.r2r .ds{opacity:.6;font-size:.68rem}
.r2r .m{font-size:1.05rem;font-weight:700;margin-top:2px}
.r2r ul{margin:3px 0 0;padding-left:14px}.r2r li{font-size:.68rem;line-height:1.35}
.r2r .wip{opacity:.7;font-style:italic}
.r2r .idle{opacity:.45}
.r2r .active{border-color:#1f6feb;background:#1f6feb10;animation:pulse 1.2s ease-in-out infinite}
.r2r .active .bd{color:#1f6feb;font-weight:600}
.r2r .done{border-color:#2ea04388;background:#2ea0430d}.r2r .done .bd{color:#2ea043;font-weight:600}
.r2r .error{border-color:#d29922;background:#d2992214}
.r2r .arr{flex:none;width:26px;height:2px;margin:0 6px 0 4px;position:relative;
  background:repeating-linear-gradient(90deg,#8889 0 4px,transparent 4px 8px)}
.r2r .arr::after{content:'';position:absolute;right:-7px;top:-5px;border:6px solid transparent;border-left:7px solid #8889;border-right:0}
.r2r .arr.flow{background:repeating-linear-gradient(90deg,#1f6feb 0 4px,transparent 4px 8px);background-size:16px 2px;animation:dash .6s linear infinite}
.r2r .arr.flow::after{border-left-color:#1f6feb}
.r2r .arr.on{background:#2ea043}.r2r .arr.on::after{border-left-color:#2ea043}
.r2r .feed{margin-top:10px;font-family:monospace;font-size:.72rem;border-top:1px dashed #8884;padding-top:6px}
.r2r .row{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.r2r .t{opacity:.5;margin-right:8px}.r2r .s{color:#1f6feb;margin-right:8px}
@keyframes pulse{0%,100%{box-shadow:0 0 0 0 #1f6feb55}50%{box-shadow:0 0 0 5px #1f6feb00}}
@keyframes dash{to{background-position:16px 0}}
</style>"""

pipeline_slot = st.empty()
pipe_shown = st.session_state.get("r2r_last_pipeline") or Pipeline()
pipe_shown.slot = pipeline_slot
pipe_shown.render()

SAMPLES = [
    "Why does Cash Main account not reconcile?",
    "Explain root cause for RB1003.",
    "Generate adjustment entries.",
    "Show unresolved breaks above materiality threshold.",
    "Show complete balance lineage.",
]

with st.container(horizontal=True):
    for i, q in enumerate(SAMPLES):
        if st.button(q, key=f"r2r_sample_{i}", icon=":material/auto_awesome:"):
            st.session_state.r2r_pending = q
    if st.button("Clear chat", icon=":material/delete:", key="r2r_clear"):
        st.session_state.r2r_messages = []
        st.session_state.pop("r2r_last_pipeline", None)
        blank = Pipeline()
        blank.slot = pipeline_slot
        blank.render()
    paced = st.toggle("Demo pacing", value=True, key="r2r_paced", help="Slow the pipeline down so each agent's steps are visible.")

# Demo pacing: seconds between revealed steps. Parallel lanes use different speeds so they finish at different times.
LANE_PACE = {"discover": 1.0, "lineage": 1.4, "monitoring": 1.8}
SEQ_PACE = {"root_cause": 1.2, "resolution": 1.0, "escalation": 1.2}

for msg in st.session_state.r2r_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("routes"):
            with st.expander("Tools used", icon=":material/hub:"):
                for r in msg["routes"]:
                    st.write(r)

prompt = st.chat_input("Ask about the financial close", submit_mode="disable") or st.session_state.pop("r2r_pending", None)
if prompt:
    st.session_state.r2r_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    pipe = Pipeline(prompt)
    pipe.slot = pipeline_slot
    pipe.status = "Processing"
    pipe.paced = paced
    raw = get_conn().raw_connection
    pool = ThreadPoolExecutor(max_workers=6)
    futures = {k: pool.submit(run_query, raw, QUERIES[k]) for k in STAGES}

    # Parallel lanes: all three start together and finish as their own query returns.
    for k in PARALLEL:
        pipe.state[k] = "active"
        pipe.log(k, f"Started {STAGES[k][2].lower()}")
    pipe.render()
    # Each lane reveals one step per tick of its own pace (immediately when pacing is off).
    lane_start = time.time()
    pending = list(PARALLEL)
    while pending:
        now = time.time() - lane_start
        changed = False
        for k in list(pending):
            if not futures[k].done():
                continue
            if k not in pipe.steps:
                try:
                    pipe.apply(k, futures[k].result())
                except Exception as exc:
                    pending.remove(k)
                    pipe.set(k, "error", f"Query failed: {exc}")
                    continue
                pipe.shown[k] = 0
            due = int(now / LANE_PACE[k]) if paced else len(pipe.steps[k])
            while pipe.shown[k] < min(due, len(pipe.steps[k])):
                pipe.shown[k] += 1
                pipe.log(k, pipe.steps[k][pipe.shown[k] - 1])
                changed = True
            if pipe.shown[k] >= len(pipe.steps[k]) and (not paced or now >= LANE_PACE[k] * (len(pipe.steps[k]) + 0.5)):
                pending.remove(k)
                pipe.shown.pop(k)
                pipe.state[k] = "done"
                pipe.log(k, "Completed")
                changed = True
        if changed:
            pipe.render()
        time.sleep(0.1)

    for k in SEQUENTIAL:
        try:
            pipe.apply(k, futures[k].result())
        except Exception as exc:
            pipe.metric[k], pipe.steps[k] = "n/a", [f"Query failed: {exc}"]
    pool.shutdown(wait=False)
    pipe.move_to("root_cause", "Merged scan results → orchestrator reasoning")
    if paced:
        pipe.reveal("root_cause", SEQ_PACE["root_cause"])

    with st.chat_message("assistant"):
        status = st.status("Querying R2R close agent...")
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.r2r_messages]
        result: dict = {}
        try:
            streamed = st.write_stream(stream_agent(history, result, agent=R2R_AGENT, on_event=pipe.on_event))
            answer, routes = parse_agent_response(result["response"])
            answer = answer or streamed
            with status:
                for r in routes:
                    st.write(r)
            status.update(label="Tools used", state="complete")
            if paced:
                pipe.move_to("resolution", "Drafting adjusting entries")
                pipe.reveal("resolution", SEQ_PACE["resolution"])
                pipe.move_to("escalation", "Applying approval thresholds")
                pipe.reveal("escalation", SEQ_PACE["escalation"])
            pipe.finish()
        except Exception as exc:
            answer, routes = f"The agent call failed: {exc}", []
            st.markdown(answer)
            status.update(label="Agent error", state="error")
            pipe.finish(error=True)

    pipe.slot = None
    st.session_state.r2r_last_pipeline = pipe
    st.session_state.r2r_messages.append({"role": "assistant", "content": answer, "routes": routes})
