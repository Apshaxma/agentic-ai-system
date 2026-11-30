"use strict";

const el = (id) => document.getElementById(id);
const apiPath = (id) => `/api/runs/${encodeURIComponent(id)}`;
const terminal = new Set(["succeeded", "failed", "cancelled"]);
const message = (status) => status.replaceAll("_", " ");
const connection = (text) => { el("connection").textContent = text; };

let current = null;
let selection = 0;
let stream = null;
let timer = null;
let nodes = new Map();
let edges = null;
let position = 0;
let follow = true;
let trace = [];
let selectedNode = null;
let lastEvent = 0;
let detailRequest = 0;

function fail(error) {
  el("error").hidden = false;
  el("error").textContent = error.message;
}

function clearError() {
  el("error").hidden = true;
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
  };
  const response = await fetch(path, options);
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(problem.detail || `Request failed (${response.status})`);
  }
  return response.json();
}

async function refreshHistory() {
  const runs = await api("/api/runs");
  const list = el("history");
  const entries = runs.map((run) => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.textContent = `${run.workflow} · ${message(run.status)} · ${run.id.slice(0, 8)}`;
    button.setAttribute("aria-current", String(run.id === current?.id));
    button.addEventListener("click", () => { selectRun(run.id).catch(fail); });
    item.append(button);
    return item;
  });
  if (!entries.length) {
    const empty = document.createElement("li");
    empty.textContent = "No runs yet.";
    entries.push(empty);
  }
  list.replaceChildren(...entries);
}

async function refreshDetails(key) {
  const request = ++detailRequest;
  const details = await api(apiPath(current.id));
  if (selection !== key || request !== detailRequest) return;
  current = details;
  render();
}

function buildGraph() {
  const graph = el("graph");
  nodes = new Map();
  edges = document.createElement("canvas");
  edges.className = "edges";
  edges.setAttribute("aria-hidden", "true");
  graph.replaceChildren(edges);
  const specs = new Map(current.workflow.tasks.map((task) => [task.id, task]));
  const depths = new Map();
  function depth(id) {
    if (!depths.has(id)) {
      depths.set(id, Math.max(-1, ...specs.get(id).dependencies.map(depth)) + 1);
    }
    return depths.get(id);
  }

  const layers = [];
  for (const task of current.workflow.tasks) {
    const level = depth(task.id);
    if (!layers[level]) layers[level] = document.createElement("div");
    layers[level].className = "graph-layer";
    const node = document.createElement("button");
    node.className = "node";
    const label = document.createElement("span");
    label.textContent = task.description;
    const status = document.createElement("span");
    status.className = "node-status";
    node.title = task.dependencies.length ? `Depends on ${task.dependencies.join(", ")}` : "No prerequisites";
    node.append(label, status);
    node.addEventListener("click", () => { selectedNode = task.id; render(); });
    layers[level].append(node);
    nodes.set(task.id, {node, status, task, level});
  }
  graph.append(...layers);
  const bypass = [...nodes.values()].some(({task, level}) =>
    task.dependencies.some((id) => level - nodes.get(id).level > 1));
  graph.classList.toggle("long-edges", bypass);
  drawEdges();
}

function drawEdges() {
  if (!edges) return;
  const graph = el("graph").getBoundingClientRect();
  const context = edges.getContext("2d");
  if (!context) return;
  const scale = window.devicePixelRatio || 1;
  edges.width = graph.width * scale;
  edges.height = graph.height * scale;
  edges.style.width = `${graph.width}px`;
  edges.style.height = `${graph.height}px`;
  context.scale(scale, scale);
  context.strokeStyle = "#77948f";
  context.fillStyle = "#77948f";
  context.lineWidth = 1.5;
  for (const {node, task, level} of nodes.values()) {
    const target = node.getBoundingClientRect();
    for (const sourceId of task.dependencies) {
      const parent = nodes.get(sourceId);
      const source = parent.node.getBoundingClientRect();
      const x1 = source.right - graph.left;
      const x2 = target.left - graph.left - 2;
      const y1 = source.top + source.height / 2 - graph.top;
      const y2 = target.top + target.height / 2 - graph.top;
      const offset = (x2 - x1) / 2;
      context.beginPath();
      context.moveTo(x1, y1);
      if (level - parent.level > 1) {
        const lane = graph.height - 18;
        context.bezierCurveTo(x1 + 12, y1, x1 + 12, lane, x1 + 19, lane);
        context.lineTo(x2 - 19, lane);
        context.bezierCurveTo(x2 - 12, lane, x2 - 12, y2, x2, y2);
      } else {
        context.bezierCurveTo(x1 + offset, y1, x2 - offset, y2, x2, y2);
      }
      context.stroke();
      context.beginPath();
      context.moveTo(x2, y2);
      context.lineTo(x2 - 6, y2 - 4);
      context.lineTo(x2 - 6, y2 + 4);
      context.fill();
    }
  }
}

new ResizeObserver(drawEdges).observe(el("graph"));

function render() {
  if (!current) return;
  const states = new Map();
  let runStatus = "queued";
  for (let i = 0; i < position; i++) {
    const event = trace[i];
    if (event.task_id) states.set(event.task_id, event);
    else runStatus = event.status;
  }
  const paused = follow && current.recovery_blocked ? " · restore the original engine and provider or cancel" : "";
  el("run-title").textContent = `${current.workflow.name} · ${message(runStatus)} · ${current.id.slice(0, 8)}${paused}`;
  el("cancel").hidden = !follow || terminal.has(current.status);
  for (const [id, {node, status}] of nodes) {
    const state = states.get(id)?.status || "pending";
    node.dataset.status = state;
    node.setAttribute("aria-pressed", String(id === selectedNode));
    status.textContent = message(state);
  }
  el("position").max = trace.length;
  el("position").value = position;
  el("event-count").textContent = `${position} / ${trace.length}`;
  el("task-output").hidden = true;
  el("approval").hidden = true;
  const selected = nodes.get(selectedNode);
  if (!selected) {
    el("task-summary").textContent = "Select a graph node to inspect its state and output.";
    return;
  }
  const event = states.get(selectedNode);
  const details = event?.detail || {};
  const summary = [selected.task.description, message(event?.status || "pending")];
  if (selected.task.dependencies.length) summary.push(`depends on ${selected.task.dependencies.join(", ")}`);
  if (details.attempt) summary.push(`attempt ${details.attempt}`);
  if (details.latency_ms != null) summary.push(`${details.latency_ms} ms`);
  if (details.error) summary.push(message(details.error));
  if (details.usage?.input_tokens != null || details.usage?.output_tokens != null) {
    summary.push(`tokens ${details.usage.input_tokens ?? "?"} in / ${details.usage.output_tokens ?? "?"} out`);
  }
  el("task-summary").textContent = summary.join(" · ");
  const output = current.tasks[selectedNode]?.output;
  if (event?.status === "succeeded" && output) {
    el("task-output").textContent = output.text;
    el("task-output").hidden = false;
  }
  if (follow && event?.status === "waiting_approval" &&
      current.tasks[selectedNode]?.status === "waiting_approval") {
    const parent = selected.task.dependencies[0];
    const preview = current.tasks[parent]?.output?.text;
    if (preview !== undefined) {
      el("action").textContent = current.tool_actions[selectedNode];
      el("approval-preview").textContent = preview;
      el("approval").hidden = false;
    }
  }
}

function append(event) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  const frame = trace.length;
  button.textContent = [
    `#${event.id}`, event.task_id || "run", message(event.kind), message(event.status),
  ].join(" · ");
  button.addEventListener("click", () => {
    if (event.task_id) selectedNode = event.task_id;
    seek(frame);
  });
  item.append(button);
  el("events").prepend(item);
}

function stopPlayback() {
  if (timer !== null) clearInterval(timer);
  timer = null;
  el("play").textContent = "Play";
  el("play").setAttribute("aria-label", "Play history");
}

function seek(frame) {
  stopPlayback();
  follow = false;
  position = frame;
  render();
}

async function selectRun(id) {
  clearError();
  const key = ++selection;
  stream?.close();
  stopPlayback();
  connection("Loading run");
  const checkpoint = await api(apiPath(id));
  if (key !== selection) return;
  current = checkpoint;
  const url = new URL(window.location.href);
  url.searchParams.set("run", id);
  window.history.replaceState({}, "", url);
  trace = [];
  position = 0;
  follow = true;
  selectedNode = null;
  lastEvent = 0;
  el("events").replaceChildren();
  el("timeline").hidden = false;
  buildGraph();
  render();
  refreshHistory().catch(fail);

  const active = new EventSource(`${apiPath(id)}/events`);
  stream = active;
  active.onopen = () => { if (key === selection) connection("Connected"); };
  active.onerror = () => { if (key === selection) connection("Reconnecting"); };
  active.addEventListener("update", (frame) => {
    if (key !== selection) return;
    const event = JSON.parse(frame.data);
    if (event.id <= lastEvent) return;
    lastEvent = event.id;
    trace.push(event);
    append(event);
    if (follow) position = trace.length;
    if (event.kind === "approval_requested" && follow) selectedNode = event.task_id;
    render();
    if (["attempt_succeeded", "approval_requested", "approval_decided", "run_finished"].includes(event.kind)) {
      refreshDetails(key).catch(fail);
    }
  });
  active.addEventListener("end", () => {
    active.close();
    if (key !== selection) return;
    connection("Run ended");
    refreshHistory().catch(fail);
  });
}

async function begin(example) {
  clearError();
  el("example").disabled = true;
  el("workflow-form").querySelector('[type="submit"]').disabled = true;
  try {
    const request = {workflow: el("workflow").value, example};
    if (!example) {
      request.query = el("query").value;
      if (el("document").value.trim()) request.document = el("document").value;
    }
    const run = await api("/api/runs", request);
    await selectRun(run.id);
  } finally {
    el("example").disabled = false;
    el("workflow-form").querySelector('[type="submit"]').disabled = false;
  }
}

async function decide(decision) {
  const id = current.id;
  const key = selection;
  const task = selectedNode;
  el("approve").disabled = true;
  el("deny").disabled = true;
  try {
    await api(`${apiPath(id)}/tasks/${encodeURIComponent(task)}/approval`, {decision});
    if (selection === key) await refreshDetails(key);
  } finally {
    el("approve").disabled = false;
    el("deny").disabled = false;
  }
}

el("workflow-form").addEventListener("submit", (event) => { event.preventDefault(); begin(false).catch(fail); });
el("example").addEventListener("click", () => { begin(true).catch(fail); });
el("position").addEventListener("input", () => seek(Number(el("position").value)));
el("live").addEventListener("click", () => {
  stopPlayback();
  follow = true;
  position = trace.length;
  render();
});
el("play").addEventListener("click", () => {
  if (timer !== null) { stopPlayback(); return; }
  follow = false;
  if (position >= trace.length) position = 0;
  el("play").textContent = "Pause";
  el("play").setAttribute("aria-label", "Pause history");
  render();
  timer = setInterval(() => {
    if (position < trace.length) position += 1;
    render();
    if (position >= trace.length) stopPlayback();
  }, 420);
});
el("approve").addEventListener("click", () => { decide("approved").catch(fail); });
el("deny").addEventListener("click", () => { decide("denied").catch(fail); });
el("cancel").addEventListener("click", async () => {
  const key = selection;
  try {
    await api(`${apiPath(current.id)}/cancel`, {});
    if (selection === key) await refreshDetails(key);
  } catch (error) {
    fail(error);
  }
});

const providerLabel = {mock: "Offline mock", ollama: "Ollama", compatible: "Compatible provider"};
api("/api/info").then(({provider}) => { el("provider").textContent = providerLabel[provider]; }).catch(fail);

const initialRun = new URL(window.location.href).searchParams.get("run");
if (initialRun) selectRun(initialRun).catch(fail);
else refreshHistory().catch(fail);
