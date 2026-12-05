/**
 * Knowledge Studio — Evaluation & Citations Page (evaluation.html)
 * Inspects citations/evidence for generated answers and runs Selected-Answer Evaluation via jQuery AJAX.
 */
(function (window, $) {
  'use strict';

  var currentKbId = '';
  var messagesByAnswerId = {};

  function getQueryParam(name) {
    var params = new URLSearchParams(window.location.search);
    return params.get(name) || '';
  }

  function renderSelectedAnswer(msg, questionText) {
    if (!msg) {
      $('#evalAnswerPanel').addClass('hidden');
      $('#evalEmptyPanel').removeClass('hidden');
      return;
    }

    $('#evalEmptyPanel').addClass('hidden');
    $('#evalAnswerPanel').removeClass('hidden');

    $('#evalQuestionText').text(questionText || 'Selected RAG Query');
    $('#evalAnswerText').text(msg.content || '');
    $('#evalStrategyBadge').text(((msg.strategy || 'vector') + ' RAG').toUpperCase());
    $('#evalAnswerIdLabel').text('Answer ID: ' + (msg.answer_id || msg.id));

    if (msg.timings && typeof msg.timings.total_ms === 'number') {
      $('#evalLatencyBadge').text(Math.round(msg.timings.total_ms) + ' ms total');
    } else {
      $('#evalLatencyBadge').text('—');
    }

    renderCitations(msg.citations || []);
    renderEvidence(msg.retrieved_evidence || []);

    if (msg.answer_id) {
      AppUI.setLastAnswerId(msg.answer_id);
      loadExistingEvaluation(msg.answer_id);
    }
  }

  function renderCitations(citations) {
    var $list = $('#evalCitationsList');
    $('#citationsCountBadge').text(citations.length);

    if (!citations.length) {
      $list.html('<p class="text-xs text-[#62776c]">No citations attached to this answer.</p>');
      return;
    }

    var html = citations.map(function (c, i) {
      var meta = c.page_number ? 'Page ' + c.page_number : (c.timestamp ? 'Timestamp ' + c.timestamp : (c.source_type || 'source'));
      return (
        '<div class="bg-[#faf8f2] border border-[#e8e6dc] rounded-2xl p-4 space-y-1.5">' +
          '<div class="flex items-center justify-between gap-2">' +
            '<span class="font-semibold text-xs text-[#18342a]">[' + (i + 1) + '] ' + AppUI.escapeHtml(c.source_name || c.source_id) + '</span>' +
            '<span class="font-mono text-[10px] px-2 py-0.5 rounded-full bg-[#d7eaed] text-[#2b6579]">' + AppUI.escapeHtml(meta) + '</span>' +
          '</div>' +
          (c.snippet ? '<p class="text-xs text-[#4f645a] leading-relaxed">' + AppUI.escapeHtml(c.snippet) + '</p>' : '') +
        '</div>'
      );
    }).join('');

    $list.html(html);
  }

  function renderEvidence(evidence) {
    var $list = $('#evalEvidenceList');
    $('#evidenceCountBadge').text(evidence.length);

    if (!evidence.length) {
      $list.html('<p class="text-xs text-[#62776c]">No retrieved evidence chunks recorded.</p>');
      return;
    }

    var html = evidence.map(function (ev, i) {
      var scorePct = (typeof ev.score === 'number') ? Math.max(0, Math.min(100, Math.round(ev.score * 100))) : null;
      return (
        '<div class="bg-[#faf8f2] border border-[#e8e6dc] rounded-2xl p-4 space-y-2">' +
          '<div class="flex items-center justify-between gap-2">' +
            '<span class="font-mono text-[11px] font-semibold text-[#18342a]">Chunk #' + (i + 1) + ' · ' + AppUI.escapeHtml(ev.source_name || ev.source_id) + '</span>' +
            (scorePct !== null ? '<span class="font-mono text-[11px] font-semibold text-[#2b6579]">Score: ' + ev.score.toFixed(3) + '</span>' : '') +
          '</div>' +
          (scorePct !== null
            ? '<div class="w-full bg-[#e2e8e3] h-1.5 rounded-full overflow-hidden"><div class="bg-[#2b6579] h-full metric-bar-fill" style="width:' + scorePct + '%"></div></div>'
            : '') +
          '<p class="text-xs text-[#4f645a] leading-relaxed whitespace-pre-wrap">' + AppUI.escapeHtml(ev.text || '') + '</p>' +
        '</div>'
      );
    }).join('');

    $list.html(html);
  }

  function renderEvaluationResult(evalRes) {
    var $grid = $('#evalMetricsGrid');
    $grid.empty();

    if (!evalRes || !evalRes.metrics || !evalRes.metrics.length) {
      $grid.html('<p class="text-xs text-[#62776c] col-span-full">No evaluation metrics yet. Click "Run Selected-Answer Evaluation" to evaluate this answer.</p>');
      return;
    }

    $('#evalModelInfo').text('Model: ' + (evalRes.evaluation_model || 'default') + ' · Strategy: ' + (evalRes.strategy || '').toUpperCase());

    evalRes.metrics.forEach(function (m) {
      var isEvaluated = m.metric_status === 'evaluated' && typeof m.metric_value === 'number';
      var isUnitMetric = isEvaluated && m.metric_value >= 0 && m.metric_value <= 1 && m.category !== 'performance' && m.category !== 'cost';
      var displayVal = isEvaluated
        ? (isUnitMetric ? (m.metric_value * 100).toFixed(1) + '%' : m.metric_value.toFixed(2))
        : m.metric_status;
      var barWidth = isUnitMetric ? Math.round(m.metric_value * 100) : (isEvaluated ? 100 : 0);

      var statusBadgeCls = m.metric_status === 'evaluated'
        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
        : 'bg-[#f5f3ec] text-[#62776c] border-[#e8e6dc]';

      $grid.append(
        '<div class="bg-[#faf8f2] border border-[#e8e6dc] rounded-2xl p-4 space-y-2">' +
          '<div class="flex items-center justify-between gap-2">' +
            '<span class="font-mono text-[11px] uppercase tracking-wider text-[#4f645a] font-semibold">' + AppUI.escapeHtml(m.metric_name.replace(/_/g, ' ')) + '</span>' +
            '<span class="text-[10px] font-mono px-2 py-0.5 rounded-full border ' + statusBadgeCls + '">' + AppUI.escapeHtml(m.metric_status) + '</span>' +
          '</div>' +
          '<div class="font-serif text-2xl text-[#18342a]">' + AppUI.escapeHtml(displayVal) + '</div>' +
          (isUnitMetric
            ? '<div class="w-full bg-[#e2e8e3] h-1.5 rounded-full overflow-hidden"><div class="bg-[#244238] h-full metric-bar-fill" style="width:' + barWidth + '%"></div></div>'
            : '') +
          (m.metric_details ? '<p class="text-[11px] text-[#62776c]">' + AppUI.escapeHtml(m.metric_details) + '</p>' : '') +
        '</div>'
      );
    });
  }

  function loadExistingEvaluation(answerId) {
    $('#evalMetricsGrid').html('<p class="text-xs text-[#62776c] col-span-full">Checking existing evaluation...</p>');
    KnowledgeApi.getAnswerEvaluation(answerId)
      .done(function (res) {
        renderEvaluationResult(res);
      })
      .fail(function () {
        renderEvaluationResult(null);
      });
  }

  function loadKnowledgeBases() {
    KnowledgeApi.listKbs()
      .done(function (kbs) {
        var $sel = $('#evalKbSelector');
        $sel.empty();
        if (!kbs || !kbs.length) {
          $sel.append('<option value="">No Knowledge Bases</option>');
          return;
        }
        var saved = AppUI.getActiveKbId();
        var exists = kbs.some(function (k) { return k.id === saved; });
        currentKbId = exists ? saved : kbs[0].id;
        AppUI.setActiveKbId(currentKbId);

        kbs.forEach(function (kb) {
          $sel.append($('<option>', { value: kb.id, text: kb.name }));
        });
        $sel.val(currentKbId);
        loadConversations();
      });
  }

  function loadConversations() {
    if (!currentKbId) return;
    KnowledgeApi.listConversations(currentKbId)
      .done(function (convs) {
        var $sel = $('#evalConvSelector');
        $sel.empty();
        if (!convs || !convs.length) {
          $sel.append('<option value="">No conversations yet</option>');
          $('#evalAnswerSelector').empty().append('<option value="">No answers available</option>');
          renderSelectedAnswer(null);
          return;
        }
        convs.forEach(function (c) {
          $sel.append($('<option>', { value: c.id, text: c.title || c.id }));
        });
        loadAnswersForConversation(convs[0].id);
      });
  }

  function loadAnswersForConversation(convId) {
    if (!convId) return;
    KnowledgeApi.getConversationMessages(convId)
      .done(function (messages) {
        messagesByAnswerId = {};
        var $ansSel = $('#evalAnswerSelector');
        $ansSel.empty();

        var pairs = [];
        var lastQuestion = '';
        (messages || []).forEach(function (m) {
          if (m.role === 'user') {
            lastQuestion = m.content;
          } else if (m.role === 'assistant' && m.answer_id) {
            messagesByAnswerId[m.answer_id] = { msg: m, question: lastQuestion };
            pairs.push({ id: m.answer_id, label: (m.strategy || 'vector').toUpperCase() + ' — ' + (lastQuestion || m.content).slice(0, 65) });
          }
        });

        if (!pairs.length) {
          $ansSel.append('<option value="">No assistant answers in this conversation</option>');
          renderSelectedAnswer(null);
          return;
        }

        pairs.forEach(function (p) {
          $ansSel.append($('<option>', { value: p.id, text: p.label }));
        });

        var targetId = getQueryParam('answer_id') || AppUI.getLastAnswerId();
        var chosenId = messagesByAnswerId[targetId] ? targetId : pairs[pairs.length - 1].id;
        $ansSel.val(chosenId);
        var entry = messagesByAnswerId[chosenId];
        renderSelectedAnswer(entry.msg, entry.question);
      });
  }

  $(function () {
    loadKnowledgeBases();

    $('#evalKbSelector').on('change', function () {
      currentKbId = $(this).val() || '';
      AppUI.setActiveKbId(currentKbId);
      loadConversations();
    });

    $('#evalConvSelector').on('change', function () {
      loadAnswersForConversation($(this).val());
    });

    $('#evalAnswerSelector').on('change', function () {
      var id = $(this).val();
      var entry = messagesByAnswerId[id];
      if (entry) renderSelectedAnswer(entry.msg, entry.question);
    });

    $('#btnRunEvaluation').on('click', function () {
      var answerId = $('#evalAnswerSelector').val() || getQueryParam('answer_id');
      if (!answerId) {
        AppUI.showToast('Select a generated answer first.', 'error');
        return;
      }

      var refAnswer = ($('#refAnswerInput').val() || '').trim() || null;
      var refCtxRaw = ($('#refContextsInput').val() || '').trim();
      var refContexts = refCtxRaw
        ? refCtxRaw.split('\n').map(function (s) { return s.trim(); }).filter(Boolean)
        : null;

      var $btn = $(this).prop('disabled', true).text('Evaluating...');

      KnowledgeApi.evaluateAnswer({
        answer_id: answerId,
        reference_answer: refAnswer,
        reference_contexts: refContexts,
      })
        .done(function (res) {
          AppUI.showToast('Evaluation completed!');
          renderEvaluationResult(res);
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Evaluation failed.', 'error');
        })
        .always(function () {
          $btn.prop('disabled', false).text('Run Selected-Answer Evaluation');
        });
    });
  });
})(window, jQuery);
