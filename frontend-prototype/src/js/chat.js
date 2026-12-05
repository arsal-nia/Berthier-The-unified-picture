/**
 * Knowledge Studio — RAG Chat Studio (chat.html)
 * Connects KB selection, conversations, and 4-strategy RAG queries via jQuery $.ajax.
 */
(function (window, $) {
  'use strict';

  var currentKbId = '';
  var currentConvId = '';
  var currentStrategy = 'vector';

  function strategyBadge(strategy) {
    var s = (strategy || 'vector').toUpperCase();
    return '<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-[#e5efe9] text-[#18342a] border border-[#cce1d5]">' + AppUI.escapeHtml(s) + ' RAG</span>';
  }

  function formatInlineMarkdown(escapedLine) {
    var codeTokens = [];
    var withTokens = escapedLine.replace(/`([^`]+)`/g, function (_, code) {
      var idx = codeTokens.length;
      codeTokens.push('<code class="inline-code">' + code + '</code>');
      return '@@CODE_TOKEN_' + idx + '@@';
    });

    withTokens = withTokens
      .replace(/\*\*([^*]+)\*\*/g, '<strong class="font-semibold text-[#18342a]">$1</strong>')
      .replace(/\*([^*]+)\*/g, '<em>$1</em>');

    return withTokens.replace(/@@CODE_TOKEN_(\d+)@@/g, function (_, idx) {
      return codeTokens[parseInt(idx, 10)] || '';
    });
  }

  function formatAnswerMarkdown(rawText) {
    if (!rawText) return '';
    var escaped = AppUI.escapeHtml(String(rawText));

    // Extract fenced code blocks first so their contents aren't parsed as lists/headings
    var codeBlocks = [];
    var text = escaped.replace(/```([a-zA-Z0-9_-]*)\n?([\s\S]*?)```/g, function (_, lang, body) {
      var idx = codeBlocks.length;
      var langAttr = lang ? ' data-lang="' + lang + '"' : '';
      codeBlocks.push('<pre class="code-block"' + langAttr + '><code>' + body.replace(/\n$/, '') + '</code></pre>');
      return '\n@@BLOCK_TOKEN_' + idx + '@@\n';
    });

    var lines = text.split(/\r?\n/);
    var html = [];
    var listType = null; // 'ul' | 'ol' | null

    function closeList() {
      if (listType) {
        html.push('</' + listType + '>');
        listType = null;
      }
    }

    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      var trimmed = line.trim();

      if (!trimmed) {
        closeList();
        continue;
      }

      var blockMatch = trimmed.match(/^@@BLOCK_TOKEN_(\d+)@@$/);
      if (blockMatch) {
        closeList();
        html.push(codeBlocks[parseInt(blockMatch[1], 10)] || '');
        continue;
      }

      var headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
      if (headingMatch) {
        closeList();
        var level = headingMatch[1].length;
        html.push('<h' + level + '>' + formatInlineMarkdown(headingMatch[2]) + '</h' + level + '>');
        continue;
      }

      var ulMatch = trimmed.match(/^[-*•]\s+(.*)$/);
      if (ulMatch) {
        if (listType !== 'ul') {
          closeList();
          listType = 'ul';
          html.push('<ul>');
        }
        html.push('<li>' + formatInlineMarkdown(ulMatch[1]) + '</li>');
        continue;
      }

      var olMatch = trimmed.match(/^\d+\.\s+(.*)$/);
      if (olMatch) {
        if (listType !== 'ol') {
          closeList();
          listType = 'ol';
          html.push('<ol>');
        }
        html.push('<li>' + formatInlineMarkdown(olMatch[1]) + '</li>');
        continue;
      }

      closeList();
      html.push('<p>' + formatInlineMarkdown(trimmed) + '</p>');
    }
    closeList();

    return html.join('');
  }

  function cleanPassageText(raw) {
    if (!raw) return '';
    return String(raw)
      .replace(/\r\n/g, '\n')
      .replace(/[ \t]{2,}/g, ' ')
      .replace(/\n{3,}/g, '\n\n')
      .trim();
  }

  function renderSourcesAndContextHtml(citations, retrievedEvidence) {
    var citList = Array.isArray(citations) ? citations : [];
    var evList = Array.isArray(retrievedEvidence) ? retrievedEvidence : [];

    // Build lookup by chunk_id for page_number/timestamp enrichment
    var citByChunk = {};
    citList.forEach(function (c) {
      if (c && c.chunk_id) citByChunk[c.chunk_id] = c;
    });

    // Normalize passages from retrieved_evidence (preferred) or citations fallback
    var passages = [];
    if (evList.length) {
      passages = evList.map(function (ev, idx) {
        var meta = ev.metadata || {};
        var matchedCit = ev.chunk_id ? citByChunk[ev.chunk_id] : null;
        var pageNum = meta.page_number || (matchedCit && matchedCit.page_number) || null;
        var timestamp = meta.timestamp || (matchedCit && matchedCit.timestamp) || null;
        return {
          index: idx + 1,
          sourceName: ev.source_name || (matchedCit && matchedCit.source_name) || ev.source_id || ('Source ' + (idx + 1)),
          sourceType: ev.source_type || (matchedCit && matchedCit.source_type) || '',
          pageNumber: pageNum,
          timestamp: timestamp,
          score: typeof ev.score === 'number' ? ev.score : null,
          text: cleanPassageText(ev.text || (matchedCit && matchedCit.snippet) || ''),
        };
      });
    } else if (citList.length) {
      passages = citList.map(function (c, idx) {
        return {
          index: idx + 1,
          sourceName: c.source_name || c.source_id || ('Source ' + (idx + 1)),
          sourceType: c.source_type || '',
          pageNumber: c.page_number || null,
          timestamp: c.timestamp || null,
          score: null,
          text: cleanPassageText(c.snippet || ''),
        };
      });
    }

    if (!citList.length && !passages.length) return '';

    // Compact source reference badges
    var refSourceList = citList.length ? citList : passages;
    var chipsHtml = refSourceList.map(function (item, idx) {
      var label = item.source_name || item.sourceName || item.source_id || ('Source ' + (idx + 1));
      var page = item.page_number || item.pageNumber;
      var ts = item.timestamp;
      var loc = page ? 'p.' + page : (ts ? ts : '');
      return (
        '<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#faf8f2] border border-[#e8e6dc] text-[11px] text-[#273931]">' +
          '<span class="font-mono font-semibold text-[#2b6579]">[' + (idx + 1) + ']</span>' +
          '<span class="font-medium truncate max-w-[220px]" title="' + AppUI.escapeHtml(label) + '">' + AppUI.escapeHtml(label) + '</span>' +
          (loc ? '<span class="font-mono text-[#62776c]">· ' + AppUI.escapeHtml(String(loc)) + '</span>' : '') +
        '</span>'
      );
    }).join('');

    // Expandable Retrieved Context Cards
    var contextSectionHtml = '';
    if (passages.length) {
      var cardsHtml = passages.map(function (p) {
        var locBadge = p.pageNumber
          ? '<span class="inline-flex items-center px-2 py-0.5 rounded-md bg-[#e5efe9] text-[#18342a] font-mono text-[10.5px] font-semibold">Page ' + AppUI.escapeHtml(String(p.pageNumber)) + '</span>'
          : (p.timestamp
              ? '<span class="inline-flex items-center px-2 py-0.5 rounded-md bg-[#e5efe9] text-[#18342a] font-mono text-[10.5px] font-semibold">' + AppUI.escapeHtml(String(p.timestamp)) + '</span>'
              : '');

        var scoreBadge = p.score !== null
          ? '<span class="font-mono text-[10.5px] text-[#62776c]">Relevance ' + p.score.toFixed(2) + '</span>'
          : '';

        return (
          '<article class="bg-[#faf8f2] border border-[#e8e6dc] rounded-xl p-3.5 sm:p-4 space-y-2">' +
            '<div class="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#e8e6dc]/80">' +
              '<div class="flex flex-wrap items-center gap-2 min-w-0">' +
                '<span class="inline-flex items-center justify-center w-5 h-5 rounded-md bg-[#244238] text-[#faf8f2] font-mono text-[10px] font-semibold shrink-0">' + p.index + '</span>' +
                '<span class="text-xs font-semibold text-[#18342a] truncate max-w-[260px] sm:max-w-sm" title="' + AppUI.escapeHtml(p.sourceName) + '">' + AppUI.escapeHtml(p.sourceName) + '</span>' +
                locBadge +
              '</div>' +
              scoreBadge +
            '</div>' +
            '<p class="text-xs sm:text-[13px] text-[#354c41] leading-relaxed whitespace-pre-line">' +
              AppUI.escapeHtml(p.text || 'No preview text available for this passage.') +
            '</p>' +
          '</article>'
        );
      }).join('');

      var countLabel = passages.length + (passages.length === 1 ? ' passage' : ' passages');
      contextSectionHtml =
        '<div class="mt-3">' +
          '<button type="button" class="btn-toggle-context inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#f5f3ec] hover:bg-[#ebe7dc] border border-[#e8e6dc] text-xs font-semibold text-[#18342a] transition-colors" aria-expanded="false">' +
            '<span>View Retrieved Context</span>' +
            '<span class="px-1.5 py-0.5 rounded-md bg-white border border-[#e8e6dc] font-mono text-[10px] text-[#4f645a]">' + countLabel + '</span>' +
            '<svg class="context-chevron w-3.5 h-3.5 text-[#4f645a]" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">' +
              '<path fill-rule="evenodd" d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z" clip-rule="evenodd" />' +
            '</svg>' +
          '</button>' +
          '<div class="retrieved-context-panel hidden mt-3 space-y-2.5">' +
            cardsHtml +
          '</div>' +
        '</div>';
    }

    return (
      '<div class="mt-4 pt-3.5 border-t border-[#e8e6dc]">' +
        '<div class="flex items-center justify-between gap-2 mb-2">' +
          '<span class="font-mono text-[10px] uppercase tracking-wider text-[#62776c] font-semibold">Sources</span>' +
        '</div>' +
        '<div class="flex flex-wrap gap-1.5">' + chipsHtml + '</div>' +
        contextSectionHtml +
      '</div>'
    );
  }

  function appendMessage(msg) {
    var $container = $('#chatMessages');
    $('#chatEmptyState').addClass('hidden');

    if (msg.role === 'user') {
      $container.append(
        '<div class="chat-message-enter flex justify-end">' +
          '<div class="max-w-2xl bg-[#244238] text-[#faf8f2] rounded-2xl rounded-br-sm px-5 py-3.5 shadow-soft text-sm leading-relaxed">' +
            AppUI.escapeHtml(msg.content) +
          '</div>' +
        '</div>'
      );
    } else {
      var answerId = msg.answer_id || '';
      if (answerId) AppUI.setLastAnswerId(answerId);

      var timingText = '';
      if (msg.timings && typeof msg.timings.total_ms === 'number') {
        timingText = Math.round(msg.timings.total_ms) + ' ms';
      }

      var evalLink = answerId
        ? '<a href="evaluation.html?answer_id=' + encodeURIComponent(answerId) + '" class="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2b6579] hover:underline">Evaluate &amp; Inspect Citations →</a>'
        : '';

      $container.append(
        '<div class="chat-message-enter flex justify-start">' +
          '<div class="max-w-3xl w-full bg-white border border-[#e8e6dc] rounded-2xl rounded-bl-sm p-5 shadow-soft">' +
            '<div class="flex flex-wrap items-center justify-between gap-2 mb-2.5">' +
              '<div class="flex items-center gap-2">' +
                strategyBadge(msg.strategy) +
                (timingText ? '<span class="text-[11px] font-mono text-[#62776c]">' + timingText + '</span>' : '') +
              '</div>' +
              evalLink +
            '</div>' +
            '<div class="ai-markdown">' + formatAnswerMarkdown(msg.content || msg.answer || '') + '</div>' +
            renderSourcesAndContextHtml(msg.citations, msg.retrieved_evidence) +
          '</div>' +
        '</div>'
      );
    }

    $container.scrollTop($container[0].scrollHeight);
  }

  function loadKnowledgeBases() {
    KnowledgeApi.listKbs()
      .done(function (kbs) {
        var $sel = $('#chatKbSelector');
        $sel.empty();
        if (!kbs || !kbs.length) {
          $sel.append('<option value="">No Knowledge Bases (create one first)</option>');
          currentKbId = '';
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
      })
      .fail(function (err) {
        AppUI.showToast(err.message || 'Could not load Knowledge Bases.', 'error');
      });
  }

  function loadConversations() {
    if (!currentKbId) return;
    KnowledgeApi.listConversations(currentKbId)
      .done(function (convs) {
        var $list = $('#conversationsList');
        $list.empty();
        if (!convs || !convs.length) {
          $list.html('<p class="text-xs text-[#62776c] px-2 py-3">No conversations yet. Ask a question to start.</p>');
          currentConvId = '';
          return;
        }

        convs.forEach(function (c) {
          var isActive = c.id === currentConvId;
          var activeCls = isActive ? 'bg-white border-[#c2ccbf] font-semibold text-[#18342a]' : 'bg-transparent border-transparent text-[#4f645a] hover:bg-white/60';
          $list.append(
            '<div class="conv-item flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl border cursor-pointer transition-all ' + activeCls + '" data-id="' + AppUI.escapeHtml(c.id) + '">' +
              '<span class="text-xs truncate flex-1">' + AppUI.escapeHtml(c.title || 'Conversation') + '</span>' +
              '<button type="button" class="btn-del-conv text-[11px] text-[#62776c] hover:text-red-700 px-1" data-id="' + AppUI.escapeHtml(c.id) + '" title="Delete">✕</button>' +
            '</div>'
          );
        });
      });
  }

  function openConversation(convId) {
    currentConvId = convId;
    loadConversations();
    $('#chatMessages').empty();

    KnowledgeApi.getConversationMessages(convId)
      .done(function (messages) {
        if (!messages || !messages.length) {
          $('#chatEmptyState').removeClass('hidden');
          return;
        }
        messages.forEach(appendMessage);
      })
      .fail(function (err) {
        AppUI.showToast(err.message || 'Failed to load conversation.', 'error');
      });
  }

  function setStrategy(strategy) {
    currentStrategy = strategy;
    $('.strategy-btn')
      .removeClass('bg-[#18342a] text-[#faf8f2] shadow-2xs')
      .addClass('bg-[#faf8f2] text-[#4f645a] border border-[#e8e6dc]');
    $('.strategy-btn[data-strategy="' + strategy + '"]')
      .addClass('bg-[#18342a] text-[#faf8f2] shadow-2xs')
      .removeClass('bg-[#faf8f2] text-[#4f645a] border border-[#e8e6dc]');
  }

  $(function () {
    loadKnowledgeBases();

    $('#chatKbSelector').on('change', function () {
      currentKbId = $(this).val() || '';
      currentConvId = '';
      AppUI.setActiveKbId(currentKbId);
      $('#chatMessages').empty();
      $('#chatEmptyState').removeClass('hidden');
      loadConversations();
    });

    $('.strategy-btn').on('click', function () {
      setStrategy($(this).data('strategy'));
    });

    $('#btnNewConversation').on('click', function () {
      currentConvId = '';
      $('#chatMessages').empty();
      $('#chatEmptyState').removeClass('hidden');
      loadConversations();
    });

    $('#conversationsList').on('click', '.conv-item', function (e) {
      if ($(e.target).hasClass('btn-del-conv')) return;
      openConversation($(this).data('id'));
    });

    $('#conversationsList').on('click', '.btn-del-conv', function (e) {
      e.stopPropagation();
      var id = $(this).data('id');
      KnowledgeApi.deleteConversation(id)
        .done(function () {
          if (currentConvId === id) {
            currentConvId = '';
            $('#chatMessages').empty();
            $('#chatEmptyState').removeClass('hidden');
          }
          loadConversations();
        });
    });

    $('#chatMessages').on('click', '.btn-toggle-context', function () {
      var $btn = $(this);
      var $panel = $btn.siblings('.retrieved-context-panel');
      var isExpanded = $btn.attr('aria-expanded') === 'true';
      $btn.attr('aria-expanded', isExpanded ? 'false' : 'true');
      $panel.toggleClass('hidden', isExpanded);
    });

    $('#chatForm').on('submit', function (e) {
      e.preventDefault();
      if (!currentKbId) {
        AppUI.showToast('Please select or create a Knowledge Base first.', 'error');
        return;
      }

      var question = ($('#chatInput').val() || '').trim();
      if (!question) return;

      var topK = parseInt($('#topKSelect').val() || '5', 10);
      $('#chatInput').val('');
      appendMessage({ role: 'user', content: question });

      var $btn = $('#btnSendChat').prop('disabled', true).text('Thinking...');

      KnowledgeApi.chatQuery({
        knowledge_base_id: currentKbId,
        question: question,
        strategy: currentStrategy,
        conversation_id: currentConvId || null,
        settings: { top_k: topK },
      })
        .done(function (res) {
          currentConvId = res.conversation_id;
          appendMessage({
            role: 'assistant',
            content: res.answer,
            strategy: res.strategy,
            answer_id: res.answer_id,
            citations: res.citations,
            retrieved_evidence: res.retrieved_evidence,
            timings: res.timings,
          });
          loadConversations();
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Query failed.', 'error');
        })
        .always(function () {
          $btn.prop('disabled', false).text('Send');
        });
    });
  });
})(window, jQuery);
