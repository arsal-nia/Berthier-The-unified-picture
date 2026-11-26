// Multi-Strategy RAG Platform Prototype Controller
const API_BASE = '/api/v1';

let currentKbId = null;
let currentConversationId = null;
let currentAnswerId = null;
let selectedStrategy = 'vector';
let pollingJobTimer = null;

// DOM Elements
const kbSelect = document.getElementById('kb-select');
const kbSourceCount = document.getElementById('kb-source-count');
const kbChunkCount = document.getElementById('kb-chunk-count');
const kbStatusBadge = document.getElementById('kb-status-badge');
const btnShowNewKb = document.getElementById('btn-show-new-kb');
const btnDeleteKb = document.getElementById('btn-delete-kb');
const newKbForm = document.getElementById('new-kb-form');
const newKbName = document.getElementById('new-kb-name');
const newKbDesc = document.getElementById('new-kb-desc');
const btnCreateKb = document.getElementById('btn-create-kb');
const btnCancelKb = document.getElementById('btn-cancel-kb');

const fileUploadInput = document.getElementById('file-upload-input');
const btnUploadFile = document.getElementById('btn-upload-file');
const urlInput = document.getElementById('url-input');
const btnAddUrl = document.getElementById('btn-add-url');
const ytInput = document.getElementById('yt-input');
const btnAddYt = document.getElementById('btn-add-yt');
const btnTriggerIngestion = document.getElementById('btn-trigger-ingestion');
const jobStatusBanner = document.getElementById('job-status-banner');
const sourcesTableBody = document.getElementById('sources-table-body');

const questionInput = document.getElementById('question-input');
const btnAskQuery = document.getElementById('btn-ask-query');
const strategyDesc = document.getElementById('strategy-desc');
const answerText = document.getElementById('answer-text');
const answerMeta = document.getElementById('answer-meta');
const citationsList = document.getElementById('citations-list');
const evidenceAccordion = document.getElementById('evidence-accordion');
const hybridSummaryContainer = document.getElementById('hybrid-summary-container');
const hybridBranches = document.getElementById('hybrid-branches');
const hybridClaims = document.getElementById('hybrid-claims');

const btnEvaluate = document.getElementById('btn-evaluate');
const refAnswerInput = document.getElementById('ref-answer-input');
const refContextInput = document.getElementById('ref-context-input');
const evalWarnings = document.getElementById('eval-warnings');
const historyList = document.getElementById('history-list');
const btnNewChat = document.getElementById('btn-new-chat');

const toastContainer = document.getElementById('toast-container');
const feedbackModal = document.getElementById('feedback-modal');
const feedbackModalTitle = document.getElementById('feedback-modal-title');
const feedbackModalBody = document.getElementById('feedback-modal-body');
const feedbackModalClose = document.getElementById('feedback-modal-close');
const feedbackModalOk = document.getElementById('feedback-modal-ok');

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function showToast(message, type = 'info', durationMs = 4000) {
  if (!toastContainer) return;
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerHTML = `
    <span>${escapeHtml(message)}</span>
    <button class="modal-close-btn" style="font-size: 1rem; padding: 0 4px;" aria-label="Dismiss">&times;</button>
  `;
  toast.querySelector('button').addEventListener('click', () => toast.remove());
  toastContainer.appendChild(toast);
  if (durationMs > 0) {
    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, durationMs);
  }
}

function showFeedbackModal(title, htmlContent, variant = 'info') {
  if (!feedbackModal) return alert(`${title}\n\n${htmlContent.replace(/<[^>]*>/g, '')}`);
  feedbackModalTitle.textContent = title;
  feedbackModalTitle.className = 'modal-title';
  if (variant === 'error') feedbackModalTitle.classList.add('modal-title-error');
  if (variant === 'success') feedbackModalTitle.classList.add('modal-title-success');
  feedbackModalBody.innerHTML = htmlContent;
  feedbackModal.style.display = 'flex';
}

function closeFeedbackModal() {
  if (feedbackModal) feedbackModal.style.display = 'none';
}

const strategyDescriptions = {
  vector: 'Vector RAG: Semantic retrieval using embeddings and vector similarity.',
  graph: 'Graph RAG: Retrieval using entities, relationships, and graph traversal.',
  grep: 'GrepRAG: Lexical retrieval using exact terms, phrases, and controlled grep-like search.',
  hybrid: 'Hybrid RAG: Parallel execution of Vector, Graph & Grep + claim grouping & synthesis.',
};

// Initialization
document.addEventListener('DOMContentLoaded', async () => {
  setupEventListeners();
  await loadKnowledgeBases();
});

function setupEventListeners() {
  // Modal close handlers
  if (feedbackModalClose) feedbackModalClose.addEventListener('click', closeFeedbackModal);
  if (feedbackModalOk) feedbackModalOk.addEventListener('click', closeFeedbackModal);
  if (feedbackModal) {
    feedbackModal.addEventListener('click', (e) => {
      if (e.target === feedbackModal) closeFeedbackModal();
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeFeedbackModal();
  });

  // Paste confirmations for links
  urlInput.addEventListener('paste', () => {
    setTimeout(() => {
      const val = urlInput.value.trim();
      if (val) showToast(`Website link pasted: ${val}`, 'info', 2500);
    }, 0);
  });

  ytInput.addEventListener('paste', () => {
    setTimeout(() => {
      const val = ytInput.value.trim();
      if (val) showToast(`YouTube link pasted: ${val}`, 'info', 2500);
    }, 0);
  });

  // Strategy selector
  document.querySelectorAll('.strategy-radio-label').forEach((label) => {
    label.addEventListener('click', () => {
      document.querySelectorAll('.strategy-radio-label').forEach((l) => l.classList.remove('selected'));
      label.classList.add('selected');
      const radio = label.querySelector('input');
      radio.checked = true;
      selectedStrategy = radio.value;
      strategyDesc.textContent = strategyDescriptions[selectedStrategy] || '';
    });
  });

  // KB Selection
  kbSelect.addEventListener('change', async (e) => {
    currentKbId = e.target.value;
    await onKnowledgeBaseChanged();
  });

  btnShowNewKb.addEventListener('click', () => {
    newKbForm.style.display = 'block';
  });

  btnCancelKb.addEventListener('click', () => {
    newKbForm.style.display = 'none';
  });

  btnCreateKb.addEventListener('click', async () => {
    const name = newKbName.value.trim();
    if (!name) return alert('Please enter a Knowledge Base name.');
    try {
      const res = await fetch(`${API_BASE}/knowledge-bases`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, description: newKbDesc.value.trim() }),
      });
      if (!res.ok) throw new Error((await res.json()).detail || 'Failed to create');
      const data = await res.json();
      newKbName.value = '';
      newKbDesc.value = '';
      newKbForm.style.display = 'none';
      await loadKnowledgeBases(data.id);
    } catch (err) {
      alert(`Error creating Knowledge Base: ${err.message}`);
    }
  });

  btnDeleteKb.addEventListener('click', async () => {
    if (!currentKbId) return;
    if (!confirm('Are you sure you want to delete this Knowledge Base and all its indexes?')) return;
    try {
      const res = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}`, { method: 'DELETE' });
      if (!res.ok) throw new Error('Delete failed');
      currentConversationId = null;
      currentAnswerId = null;
      resetEvaluationDisplay();
      await loadKnowledgeBases();
    } catch (err) {
      alert(`Error deleting KB: ${err.message}`);
    }
  });

  // Add Sources
  btnUploadFile.addEventListener('click', async () => {
    if (!currentKbId) return alert('Select or create a Knowledge Base first.');
    const file = fileUploadInput.files[0];
    if (!file) return alert('Please choose a file to upload.');

    const formData = new FormData();
    formData.append('file', file);

    try {
      btnUploadFile.disabled = true;
      btnUploadFile.textContent = 'Uploading...';
      const res = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}/sources/files`, {
        method: 'POST',
        body: formData,
      });
      if (!res.ok) throw new Error((await res.json()).detail || 'Upload failed');
      fileUploadInput.value = '';
      await loadSources();
      await onKnowledgeBaseChanged();
      showToast(`Document "${file.name}" uploaded! Click "Process & Index Knowledge Base" to ingest.`, 'success');
    } catch (err) {
      showFeedbackModal(
        'Document Upload Failed',
        `<p>Could not upload <strong>${escapeHtml(file.name)}</strong>.</p>
         <div class="modal-reason-item">
           <div class="modal-reason-detail">${escapeHtml(err.message)}</div>
         </div>`,
        'error'
      );
    } finally {
      btnUploadFile.disabled = false;
      btnUploadFile.textContent = 'Upload Document';
    }
  });

  btnAddUrl.addEventListener('click', async () => {
    if (!currentKbId) return alert('Select a Knowledge Base first.');
    const url = urlInput.value.trim();
    if (!url) return alert('Enter a valid URL.');

    try {
      btnAddUrl.disabled = true;
      const res = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}/sources/url`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      });
      if (!res.ok) throw new Error((await res.json()).detail || 'Failed to add URL');
      urlInput.value = '';
      await loadSources();
      await onKnowledgeBaseChanged();
      showToast(`Website link added! Click "Process & Index Knowledge Base" to scrape and ingest.`, 'success');
    } catch (err) {
      showFeedbackModal(
        'Website Link Cannot Be Scraped',
        `<p>The website link could not be added for scraping:</p>
         <div class="modal-reason-item">
           <div class="modal-reason-source">${escapeHtml(url)}</div>
           <div class="modal-reason-detail">Reason: ${escapeHtml(err.message)}</div>
         </div>`,
        'error'
      );
    } finally {
      btnAddUrl.disabled = false;
    }
  });

  btnAddYt.addEventListener('click', async () => {
    if (!currentKbId) return alert('Select a Knowledge Base first.');
    const url = ytInput.value.trim();
    if (!url) return alert('Enter a YouTube URL.');

    try {
      btnAddYt.disabled = true;
      const res = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}/sources/youtube`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      });
      if (!res.ok) throw new Error((await res.json()).detail || 'Failed to add YouTube video');
      ytInput.value = '';
      await loadSources();
      await onKnowledgeBaseChanged();
      showToast(`YouTube link added! Click "Process & Index Knowledge Base" to fetch transcript and ingest.`, 'success');
    } catch (err) {
      showFeedbackModal(
        'YouTube Link Error',
        `<p>The YouTube link could not be added:</p>
         <div class="modal-reason-item">
           <div class="modal-reason-source">${escapeHtml(url)}</div>
           <div class="modal-reason-detail">Reason: ${escapeHtml(err.message)}</div>
         </div>`,
        'error'
      );
    } finally {
      btnAddYt.disabled = false;
    }
  });

  // Ingestion Trigger
  btnTriggerIngestion.addEventListener('click', async () => {
    if (!currentKbId) return alert('Select a Knowledge Base first.');
    try {
      btnTriggerIngestion.disabled = true;
      btnTriggerIngestion.textContent = 'Starting Ingestion...';
      const res = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}/ingestion-jobs`, { method: 'POST' });
      if (!res.ok) throw new Error('Failed to start ingestion job');
      const data = await res.json();
      showToast('Ingestion started. Processing sources...', 'info');
      startPollingJob(data.job_id);
    } catch (err) {
      showFeedbackModal(
        'Ingestion Error',
        `<p>Failed to start ingestion job:</p>
         <div class="modal-reason-item">
           <div class="modal-reason-detail">${escapeHtml(err.message)}</div>
         </div>`,
        'error'
      );
      btnTriggerIngestion.disabled = false;
      btnTriggerIngestion.textContent = '⚙️ Process & Index Knowledge Base';
    }
  });

  // Ask Question
  btnAskQuery.addEventListener('click', async () => {
    const question = questionInput.value.trim();
    if (!question) return alert('Please enter a question.');
    if (!currentKbId) return alert('Select a Knowledge Base first.');

    try {
      btnAskQuery.disabled = true;
      btnAskQuery.textContent = 'Generating Answer...';
      answerText.textContent = 'Running retrieval and generation...';

      const payload = {
        knowledge_base_id: currentKbId,
        question: question,
        strategy: selectedStrategy,
        conversation_id: currentConversationId,
        settings: { top_k: 5 },
      };

      const res = await fetch(`${API_BASE}/chat/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) throw new Error((await res.json()).detail || 'Query execution failed');
      const data = await res.json();
      currentAnswerId = data.answer_id;
      currentConversationId = data.conversation_id;

      renderAnswer(data);
      await loadHistory();
      resetEvaluationDisplay(data.timings);
    } catch (err) {
      answerText.textContent = `Error: ${err.message}`;
    } finally {
      btnAskQuery.disabled = false;
      btnAskQuery.textContent = 'Ask Question 🚀';
    }
  });

  // Evaluate Answer
  btnEvaluate.addEventListener('click', async () => {
    if (!currentAnswerId) return alert('Generate an answer first before evaluating.');

    try {
      btnEvaluate.disabled = true;
      btnEvaluate.textContent = 'Evaluating...';

      const refAnswer = refAnswerInput.value.trim() || null;
      const refCtx = refContextInput.value.trim() ? [refContextInput.value.trim()] : null;

      const res = await fetch(`${API_BASE}/evaluations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          answer_id: currentAnswerId,
          reference_answer: refAnswer,
          reference_contexts: refCtx,
        }),
      });

      if (!res.ok) throw new Error((await res.json()).detail || 'Evaluation failed');
      const data = await res.json();
      renderEvaluation(data);
    } catch (err) {
      alert(`Evaluation error: ${err.message}`);
    } finally {
      btnEvaluate.disabled = false;
      btnEvaluate.textContent = '📊 Evaluate This Answer';
    }
  });

  // New Chat
  btnNewChat.addEventListener('click', () => {
    currentConversationId = null;
    currentAnswerId = null;
    questionInput.value = '';
    answerText.textContent = 'Submit a question above to see the generated answer and retrieved evidence.';
    citationsList.innerHTML = '<span style="font-size: 0.8rem; color: var(--text-muted);">No citations yet.</span>';
    evidenceAccordion.innerHTML = '<div style="padding: 10px; font-size: 0.8rem; color: var(--text-muted);">No evidence retrieved yet.</div>';
    hybridSummaryContainer.style.display = 'none';
    resetEvaluationDisplay();
  });
}

async function loadKnowledgeBases(preferredId = null) {
  try {
    const res = await fetch(`${API_BASE}/knowledge-bases`);
    const kbs = await res.json();
    kbSelect.innerHTML = '';

    if (!kbs || kbs.length === 0) {
      // Auto-create a default KB if none exists
      const createRes = await fetch(`${API_BASE}/knowledge-bases`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: 'Default Knowledge Base', description: 'Primary working KB' }),
      });
      const defKb = await createRes.json();
      return loadKnowledgeBases(defKb.id);
    }

    kbs.forEach((kb) => {
      const opt = document.createElement('option');
      opt.value = kb.id;
      opt.textContent = `${kb.name} (${kb.source_count} sources)`;
      kbSelect.appendChild(opt);
    });

    currentKbId = preferredId || (kbs.length > 0 ? kbs[0].id : null);
    kbSelect.value = currentKbId;
    await onKnowledgeBaseChanged();
  } catch (err) {
    console.error('Failed to load KBs:', err);
  }
}

async function onKnowledgeBaseChanged() {
  if (!currentKbId) return;
  // Get KB stats
  try {
    const res = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}`);
    const kb = await res.json();
    kbSourceCount.textContent = kb.source_count;
    kbChunkCount.textContent = kb.chunk_count;
    kbStatusBadge.textContent = kb.status;
    kbStatusBadge.className = `status-badge status-${kb.status.toLowerCase()}`;
    await loadSources();
    await loadHistory();
  } catch (err) {
    console.error('Failed to load KB details:', err);
  }
}

async function loadSources() {
  if (!currentKbId) return;
  try {
    const res = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}/sources`);
    const sources = await res.json();
    sourcesTableBody.innerHTML = '';

    if (!sources || sources.length === 0) {
      sourcesTableBody.innerHTML = '<tr><td colspan="5" style="text-align: center; color: var(--text-muted);">No sources added yet.</td></tr>';
      return;
    }

    sources.forEach((s) => {
      const tr = document.createElement('tr');
      const errTooltip = s.error_message ? ` title="${escapeHtml(s.error_message)}"` : '';
      tr.innerHTML = `
        <td title="${escapeHtml(s.source_uri)}" style="max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
          ${escapeHtml(s.source_name)}
        </td>
        <td style="text-transform: capitalize;">${escapeHtml(s.source_type)}</td>
        <td>
          <span class="status-badge status-${escapeHtml(s.status.toLowerCase())}"${errTooltip}>${escapeHtml(s.status)}</span>
        </td>
        <td>${s.chunk_count}</td>
        <td>
          <button class="btn-danger" style="padding: 2px 6px; font-size: 0.75rem;" onclick="deleteSource('${escapeHtml(s.id)}')">✕</button>
        </td>
      `;
      sourcesTableBody.appendChild(tr);
    });
  } catch (err) {
    console.error('Failed to load sources:', err);
  }
}

window.deleteSource = async function (sourceId) {
  if (!confirm('Delete this source and clean its indexes?')) return;
  try {
    const res = await fetch(`${API_BASE}/sources/${sourceId}`, { method: 'DELETE' });
    if (!res.ok) throw new Error('Failed to delete');
    await loadSources();
    await onKnowledgeBaseChanged();
  } catch (err) {
    alert(`Error: ${err.message}`);
  }
};

function startPollingJob(jobId) {
  if (pollingJobTimer) clearInterval(pollingJobTimer);
  jobStatusBanner.style.display = 'block';

  pollingJobTimer = setInterval(async () => {
    try {
      const res = await fetch(`${API_BASE}/jobs/${jobId}`);
      const job = await res.json();
      jobStatusBanner.textContent = `Ingestion: ${job.status.toUpperCase()} (${job.processed_sources}/${job.total_sources} sources)`;

      if (['completed', 'failed', 'partially_failed'].includes(job.status)) {
        clearInterval(pollingJobTimer);
        btnTriggerIngestion.disabled = false;
        btnTriggerIngestion.textContent = '⚙️ Process & Index Knowledge Base';
        jobStatusBanner.textContent = `Ingestion finished: ${job.status} (${job.processed_sources}/${job.total_sources})`;
        if (job.error_message) {
          jobStatusBanner.textContent += ` - Warning: ${job.error_message}`;
        }
        await loadSources();
        await onKnowledgeBaseChanged();

        // Inspect sources for per-source failure reasons (website / YouTube / document)
        try {
          const srcRes = await fetch(`${API_BASE}/knowledge-bases/${currentKbId}/sources`);
          const allSources = await srcRes.json();
          const failedSources = (allSources || []).filter((s) => s.status === 'failed');

          if (failedSources.length > 0) {
            const itemsHtml = failedSources
              .map((s) => {
                let label = 'Source failed';
                if (s.source_type === 'website') label = 'Website link cannot be scraped';
                else if (s.source_type === 'youtube') label = 'YouTube transcript unavailable';
                else if (s.source_type === 'document') label = 'Document ingestion failed';
                const reason = s.error_message || 'Unknown error';
                return `
                  <div class="modal-reason-item">
                    <div class="modal-reason-source">${escapeHtml(label)}: ${escapeHtml(s.source_name)}</div>
                    <div class="modal-reason-detail">Reason: ${escapeHtml(reason)}</div>
                  </div>
                `;
              })
              .join('');

            const summaryText =
              job.processed_sources > 0
                ? `<p>${job.processed_sources} source(s) succeeded, but ${failedSources.length} source(s) failed:</p>`
                : `<p>Ingestion failed for ${failedSources.length} source(s):</p>`;

            showFeedbackModal('Ingestion Warning — Some Sources Failed', summaryText + itemsHtml, 'error');
            showToast(`Ingestion finished with ${failedSources.length} failed source(s).`, 'warning', 5000);
          } else if (job.status === 'completed') {
            showToast(`Ingestion completed! ${job.processed_sources} source(s) processed and indexed.`, 'success', 5000);
            showFeedbackModal(
              'Ingestion Completed',
              `<p>All <strong>${job.processed_sources}</strong> source(s) were scraped, chunked, and indexed successfully.</p>`,
              'success'
            );
          }
        } catch (srcErr) {
          console.error('Failed to inspect source statuses:', srcErr);
        }
      }
    } catch (e) {
      clearInterval(pollingJobTimer);
      btnTriggerIngestion.disabled = false;
    }
  }, 1200);
}

function renderAnswer(data) {
  answerText.textContent = data.answer;
  const timings = data.timings || {};
  const tokens = data.token_usage || {};
  answerMeta.innerHTML = `
    <span class="meta-pill">Strategy: ${data.strategy.toUpperCase()}</span>
    <span class="meta-pill">Total: ${timings.total_ms || 0} ms</span>
    <span class="meta-pill">Tokens: ${tokens.total_tokens || 0}</span>
    <span class="meta-pill">Cost: $${(tokens.cost_usd || 0).toFixed(5)}</span>
  `;

  // Citations
  citationsList.innerHTML = '';
  if (data.citations && data.citations.length > 0) {
    data.citations.forEach((c) => {
      const span = document.createElement('span');
      span.className = 'meta-pill';
      span.style.color = '#38bdf8';
      let title = `[${c.source_name}`;
      if (c.page_number) title += ` p.${c.page_number}`;
      if (c.timestamp) title += ` @ ${c.timestamp}`;
      title += ']';
      span.textContent = title;
      if (c.snippet) span.title = c.snippet;
      citationsList.appendChild(span);
    });
  } else {
    citationsList.innerHTML = '<span style="font-size: 0.8rem; color: var(--text-muted);">No explicit citations.</span>';
  }

  // Evidence Accordion
  evidenceAccordion.innerHTML = '';
  if (data.retrieved_evidence && data.retrieved_evidence.length > 0) {
    data.retrieved_evidence.forEach((ev, idx) => {
      const item = document.createElement('div');
      item.innerHTML = `
        <div class="accordion-item-header" onclick="toggleAccordion('acc-${idx}')">
          <span>#${idx + 1}: ${escapeHtml(ev.source_name)} (${escapeHtml(ev.source_type)})</span>
          <span>Score: ${ev.score !== undefined ? escapeHtml(ev.score) : 'N/A'} ▾</span>
        </div>
        <div class="accordion-item-content" id="acc-${idx}" style="display: none; white-space: pre-wrap;">${escapeHtml(ev.text)}</div>
      `;
      evidenceAccordion.appendChild(item);
    });
  } else {
    evidenceAccordion.innerHTML = '<div style="padding: 10px; font-size: 0.8rem; color: var(--text-muted);">No evidence passages.</div>';
  }

  // Hybrid synthesis rendering
  if (data.strategy === 'hybrid' && (data.branch_summaries || data.claims)) {
    hybridSummaryContainer.style.display = 'block';
    hybridBranches.innerHTML = '';
    (data.branch_summaries || []).forEach((b) => {
      const bBadge = document.createElement('div');
      bBadge.className = 'meta-pill';
      bBadge.innerHTML = `<strong>${escapeHtml(b.strategy.toUpperCase())}</strong>: ${escapeHtml(b.status)} (${b.latency_ms} ms, ${b.evidence_count} chunks)`;
      hybridBranches.appendChild(bBadge);
    });

    const claimsCount = data.claims ? data.claims.length : 0;
    hybridClaims.innerHTML = `<strong>Deduplicated Claims Synthesized (${claimsCount}):</strong><br/>`;
    if (data.claims) {
      data.claims.forEach((c) => {
        hybridClaims.innerHTML += `<div style="margin-top: 4px;">• [${escapeHtml((c.branches || []).join(', '))}] ${escapeHtml(c.canonical_text)}</div>`;
      });
    }
  } else {
    hybridSummaryContainer.style.display = 'none';
  }
}

window.toggleAccordion = function (id) {
  const el = document.getElementById(id);
  if (el) {
    el.style.display = el.style.display === 'none' ? 'block' : 'none';
  }
};

function resetEvaluationDisplay(timings = {}) {
  document.getElementById('status-faithfulness').textContent = 'Waiting';
  document.getElementById('status-faithfulness').className = 'status-badge status-unavailable';
  document.getElementById('score-faithfulness').textContent = '-';

  document.getElementById('status-relevancy').textContent = 'Waiting';
  document.getElementById('status-relevancy').className = 'status-badge status-unavailable';
  document.getElementById('score-relevancy').textContent = '-';

  document.getElementById('status-precision').textContent = 'Waiting';
  document.getElementById('status-precision').className = 'status-badge status-unavailable';
  document.getElementById('score-precision').textContent = '-';

  document.getElementById('status-recall').textContent = 'Unavailable';
  document.getElementById('status-recall').className = 'status-badge status-unavailable';
  document.getElementById('score-recall').textContent = '-';

  document.getElementById('status-correctness').textContent = 'Unavailable';
  document.getElementById('status-correctness').className = 'status-badge status-unavailable';
  document.getElementById('score-correctness').textContent = '-';

  document.getElementById('score-latency').textContent = `${(timings.total_ms || 0).toFixed(0)} ms`;
  evalWarnings.textContent = '';
}

function renderEvaluation(data) {
  evalWarnings.textContent = (data.warnings || []).join(' | ');

  data.metrics.forEach((m) => {
    let elScore = null;
    let elStatus = null;
    let elDesc = null;

    if (m.metric_name === 'faithfulness') {
      elScore = document.getElementById('score-faithfulness');
      elStatus = document.getElementById('status-faithfulness');
      elDesc = document.getElementById('desc-faithfulness');
    } else if (m.metric_name === 'answer_relevancy') {
      elScore = document.getElementById('score-relevancy');
      elStatus = document.getElementById('status-relevancy');
      elDesc = document.getElementById('desc-relevancy');
    } else if (m.metric_name === 'context_precision') {
      elScore = document.getElementById('score-precision');
      elStatus = document.getElementById('status-precision');
      elDesc = document.getElementById('desc-precision');
    } else if (m.metric_name === 'context_recall') {
      elScore = document.getElementById('score-recall');
      elStatus = document.getElementById('status-recall');
      elDesc = document.getElementById('desc-recall');
    } else if (m.metric_name === 'answer_correctness') {
      elScore = document.getElementById('score-correctness');
      elStatus = document.getElementById('status-correctness');
      elDesc = document.getElementById('desc-correctness');
    } else if (m.metric_name === 'total_latency') {
      elScore = document.getElementById('score-latency');
      elStatus = document.getElementById('status-latency');
      elDesc = document.getElementById('desc-latency');
    }

    if (elScore && elStatus) {
      elStatus.textContent = m.metric_status;
      elStatus.className = `status-badge status-${m.metric_status}`;
      elScore.textContent = m.metric_value !== null && m.metric_value !== undefined ? m.metric_value : '-';
      if (m.metric_details && elDesc) {
        elDesc.textContent = m.metric_details;
        elDesc.title = m.metric_details;
      }
    }
  });
}

async function loadHistory() {
  if (!currentConversationId) {
    historyList.innerHTML = '<p style="font-size: 0.85rem; color: var(--text-muted);">No queries in this session yet.</p>';
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/conversations/${currentConversationId}`);
    if (!res.ok) return;
    const messages = await res.json();
    historyList.innerHTML = '';
    messages.forEach((m) => {
      const div = document.createElement('div');
      div.className = 'history-item';
      const roleBadge = m.role === 'user' ? '👤 User' : `🤖 ${m.strategy || 'Assistant'}`;
      div.innerHTML = `
        <div style="font-weight: 600; color: #94a3b8; font-size: 0.75rem;">${escapeHtml(roleBadge)}</div>
        <div>${escapeHtml(m.content.slice(0, 100))}${m.content.length > 100 ? '...' : ''}</div>
      `;
      historyList.appendChild(div);
    });
  } catch (err) {
    console.error('Failed to load history:', err);
  }
}
