const state = { documents: [], analytics: null, queryId: null };

const el = {
  runtime: document.querySelector("#runtime-label"),
  documents: document.querySelector("#document-list"),
  docTotal: document.querySelector("#doc-total"),
  file: document.querySelector("#file-input"),
  form: document.querySelector("#ask-form"),
  input: document.querySelector("#question-input"),
  askButton: document.querySelector("#ask-button"),
  suggestions: document.querySelector("#suggestions"),
  card: document.querySelector("#answer-card"),
  question: document.querySelector("#answer-question"),
  answer: document.querySelector("#answer-text"),
  badge: document.querySelector("#grounding-badge"),
  warning: document.querySelector("#warning-box"),
  citations: document.querySelector("#citation-list"),
  citationCount: document.querySelector("#citation-count"),
  queryMetrics: document.querySelector("#query-metrics"),
  toast: document.querySelector("#toast"),
};

function escapeText(value) {
  const node = document.createElement("span");
  node.textContent = value ?? "";
  return node.innerHTML;
}

async function request(url, options) {
  const response = await fetch(url, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `${response.status} ${response.statusText}`);
  return body;
}

function toast(message, error = false) {
  el.toast.textContent = message;
  el.toast.className = `toast show${error ? " error" : ""}`;
  window.setTimeout(() => { el.toast.className = "toast"; }, 3200);
}

function renderDocuments() {
  el.docTotal.textContent = state.documents.length;
  el.documents.innerHTML = state.documents.map((document) => `
    <article class="document-card" title="${escapeText(document.filename)}">
      <span class="doc-icon">${escapeText(document.filename.split(".").pop().toUpperCase())}</span>
      <div>
        <h3>${escapeText(document.title)}</h3>
        <p>${document.chunk_count} evidence chunks</p>
      </div>
    </article>`).join("") || `<p class="empty-evidence">No documents indexed.</p>`;
}

function percent(value) {
  return `${Math.round((value || 0) * 100)}%`;
}

function renderAnalytics() {
  const data = state.analytics;
  document.querySelector("#metric-grounding").textContent = data.query_count ? percent(data.average_grounding_score) : "—";
  document.querySelector("#metric-latency").textContent = data.query_count ? `${data.average_latency_ms}ms` : "—";
  document.querySelector("#metric-cache").textContent = data.query_count ? percent(data.cache_hit_rate) : "—";
  document.querySelector("#metric-helpful").textContent = data.helpful_rate === null ? "—" : percent(data.helpful_rate);
  document.querySelector("#metric-cost").textContent = `$${Number(data.total_estimated_cost_usd).toFixed(4)}`;
}

function answerWithCitationMarks(answer) {
  return escapeText(answer).replace(/\[(S\d+)\]/g, '<span class="cite-mark">$1</span>');
}

function renderAnswer(result, question) {
  state.queryId = result.query_id;
  el.card.classList.remove("hidden");
  el.question.textContent = question;
  el.answer.innerHTML = answerWithCitationMarks(result.answer);
  el.badge.textContent = `${result.grounded ? "Grounded" : "Review"} · ${percent(result.grounding_score)}`;
  el.badge.classList.toggle("flagged", !result.grounded);
  el.warning.textContent = result.warning || "";
  el.warning.classList.toggle("hidden", !result.warning);
  el.citationCount.textContent = `${result.citations.length} source${result.citations.length === 1 ? "" : "s"}`;
  el.citations.innerHTML = result.citations.map((citation) => `
    <article class="citation-card">
      <div class="citation-top">
        <div class="citation-source">
          <span class="source-key">${escapeText(citation.key)}</span>
          <div><strong>${escapeText(citation.document_title)}</strong><small>${escapeText(citation.source)}</small></div>
        </div>
        <span class="relevance">${percent(citation.score)} relevant</span>
      </div>
      <details><summary>View retrieved passage</summary><blockquote>${escapeText(citation.excerpt)}</blockquote></details>
    </article>`).join("") || `<p class="empty-evidence">No source passage was cited because the system abstained.</p>`;
  const metrics = result.metrics;
  el.queryMetrics.innerHTML = `
    <span><strong>${metrics.latency_ms}ms</strong> total</span>
    <span><strong>${metrics.input_tokens + metrics.output_tokens + metrics.embedding_tokens}</strong> tokens</span>
    <span><strong>$${Number(metrics.estimated_cost_usd).toFixed(6)}</strong> estimated</span>
    <span><strong>${metrics.cache_hit ? "Cache" : "Fresh"}</strong> response</span>`;
  document.querySelectorAll(".feedback button").forEach((button) => button.classList.remove("selected"));
  el.card.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function ask(question) {
  el.askButton.disabled = true;
  el.askButton.firstElementChild.textContent = "Checking evidence…";
  try {
    const result = await request("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    renderAnswer(result, question);
    state.analytics = await request("/api/analytics");
    renderAnalytics();
  } catch (error) {
    toast(error.message, true);
  } finally {
    el.askButton.disabled = false;
    el.askButton.firstElementChild.textContent = "Ask Groundline";
  }
}

el.form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = el.input.value.trim();
  if (question) ask(question);
});

el.input.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key === "Enter") el.form.requestSubmit();
});

el.suggestions.querySelectorAll("button").forEach((button) => {
  button.addEventListener("click", () => {
    el.input.value = button.textContent;
    ask(button.textContent);
  });
});

el.file.addEventListener("change", async () => {
  if (!el.file.files.length) return;
  const body = new FormData();
  body.append("file", el.file.files[0]);
  try {
    const result = await request("/api/documents", { method: "POST", body });
    state.documents = await request("/api/documents");
    renderDocuments();
    toast(`Indexed ${result.document.title} into ${result.document.chunk_count} chunks.`);
  } catch (error) {
    toast(error.message, true);
  } finally {
    el.file.value = "";
  }
});

document.querySelectorAll(".feedback button").forEach((button) => {
  button.addEventListener("click", async () => {
    if (!state.queryId) return;
    try {
      await request("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query_id: state.queryId, rating: button.dataset.rating, comment: "" }),
      });
      document.querySelectorAll(".feedback button").forEach((item) => item.classList.remove("selected"));
      button.classList.add("selected");
      state.analytics = await request("/api/analytics");
      renderAnalytics();
      toast("Feedback recorded. Thank you.");
    } catch (error) {
      toast(error.message, true);
    }
  });
});

async function initialize() {
  try {
    const [health, documents, analytics] = await Promise.all([
      request("/api/health"), request("/api/documents"), request("/api/analytics"),
    ]);
    el.runtime.textContent = `${health.mode} · ${health.model}`;
    state.documents = documents;
    state.analytics = analytics;
    renderDocuments();
    renderAnalytics();
  } catch (error) {
    toast(`Could not initialize Groundline: ${error.message}`, true);
  }
}

initialize();

