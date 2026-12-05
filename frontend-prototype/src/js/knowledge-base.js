/**
 * Knowledge Studio — Knowledge Base Management (knowledge-base.html)
 * Connects KB CRUD, file/URL/YouTube source ingestion, and job polling via jQuery AJAX.
 */
(function (window, $) {
  'use strict';

  var currentKbId = '';
  var allSources = [];
  var activeCategory = 'all';
  var pollTimer = null;

  function normalizeSourceType(rawType) {
    var t = (rawType || '').toLowerCase();
    if (t === 'url' || t === 'web' || t === 'website') return 'web';
    if (t === 'youtube' || t === 'video') return 'video';
    return 'pdf';
  }

  function typeBadgeHtml(normType, rawType) {
    var label = (rawType || normType).toUpperCase();
    if (normType === 'web') {
      return '<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-mono font-semibold bg-[#d7eaed] text-[#2b6579]">' + AppUI.escapeHtml(label) + '</span>';
    }
    if (normType === 'video') {
      return '<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-mono font-semibold bg-[#f5e6e6] text-[#9b3b3b]">' + AppUI.escapeHtml(label) + '</span>';
    }
    return '<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-mono font-semibold bg-[#e5efe9] text-[#244238]">' + AppUI.escapeHtml(label) + '</span>';
  }

  function statusBadgeHtml(status) {
    var s = (status || 'pending').toLowerCase();
    if (s === 'indexed' || s === 'completed' || s === 'ready') {
      return '<span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200"><span class="w-1.5 h-1.5 rounded-full bg-emerald-600"></span>Indexed</span>';
    }
    if (s === 'failed' || s === 'error') {
      return '<span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-red-50 text-red-700 border border-red-200"><span class="w-1.5 h-1.5 rounded-full bg-red-600"></span>Failed</span>';
    }
    return '<span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200"><span class="w-1.5 h-1.5 rounded-full bg-amber-500 animate-status-pulse"></span>' + AppUI.escapeHtml(status || 'Pending') + '</span>';
  }

  function loadKnowledgeBases(preferredId) {
    return KnowledgeApi.listKbs()
      .done(function (kbs) {
        var $select = $('#kbSelector');
        $select.empty();

        if (!kbs || !kbs.length) {
          $select.append('<option value="">No Knowledge Bases yet</option>');
          currentKbId = '';
          AppUI.setActiveKbId('');
          renderSources([]);
          updateStats(null, []);
          return;
        }

        var savedId = preferredId || AppUI.getActiveKbId();
        var found = kbs.some(function (kb) { return kb.id === savedId; });
        currentKbId = found ? savedId : kbs[0].id;
        AppUI.setActiveKbId(currentKbId);

        kbs.forEach(function (kb) {
          $select.append(
            $('<option>', { value: kb.id, text: kb.name + ' (' + (kb.source_count || 0) + ' sources)' })
          );
        });
        $select.val(currentKbId);
        loadActiveKbDetails();
      })
      .fail(function (err) {
        AppUI.showToast(err.message || 'Failed to load knowledge bases.', 'error');
      });
  }

  function loadActiveKbDetails() {
    if (!currentKbId) return;
    $.when(KnowledgeApi.getKb(currentKbId), KnowledgeApi.listSources(currentKbId))
      .done(function (kb, sources) {
        allSources = sources || [];
        updateStats(kb, allSources);
        renderSources(allSources);
      })
      .fail(function (err) {
        AppUI.showToast(err.message || 'Failed to load sources.', 'error');
      });
  }

  function updateStats(kb, sources) {
    var list = sources || [];
    var pdfCount = 0;
    var webCount = 0;
    var videoCount = 0;
    var totalChunks = 0;

    list.forEach(function (s) {
      var nt = normalizeSourceType(s.source_type);
      if (nt === 'pdf') pdfCount++;
      else if (nt === 'web') webCount++;
      else if (nt === 'video') videoCount++;
      totalChunks += (s.chunk_count || 0);
    });

    if (kb && typeof kb.chunk_count === 'number' && kb.chunk_count > totalChunks) {
      totalChunks = kb.chunk_count;
    }

    $('#statSourcesCount').text(list.length);
    $('#statChunksCount').text(totalChunks.toLocaleString());
    $('#statBreakdown').text(pdfCount + ' Docs · ' + webCount + ' Web · ' + videoCount + ' YouTube');

    $('#countAll').text(list.length);
    $('#countPdf').text(pdfCount);
    $('#countWeb').text(webCount);
    $('#countVideo').text(videoCount);
  }

  function getSourceDisplayName(s) {
    return (s && (s.source_name || s.source_uri || s.id)) || '';
  }

  function renderSources(sources) {
    var $tbody = $('#sourcesTableBody');
    var search = ($('#tableSearchInput').val() || '').toLowerCase().trim();
    var filtered = (sources || []).filter(function (s) {
      var nt = normalizeSourceType(s.source_type);
      var name = (s.source_name || s.source_uri || '').toLowerCase();
      var matchesCat = activeCategory === 'all' || nt === activeCategory;
      var matchesSearch = !search || name.indexOf(search) !== -1;
      return matchesCat && matchesSearch;
    });

    $('#displayedRowCount').text(filtered.length);

    if (!filtered.length) {
      $tbody.empty();
      $('#tableEmptyState').removeClass('hidden');
      return;
    }

    $('#tableEmptyState').addClass('hidden');
    var html = filtered.map(function (s) {
      var nt = normalizeSourceType(s.source_type);
      var displayName = getSourceDisplayName(s);
      var chunks = s.chunk_count || 0;
      return (
        '<tr class="source-row hover:bg-[#faf8f2]/70 transition-colors" data-id="' + AppUI.escapeHtml(s.id) + '">' +
          '<td class="py-3.5 px-4 font-semibold text-[#18342a]">' + AppUI.escapeHtml(displayName) + '</td>' +
          '<td class="py-3.5 px-4">' + typeBadgeHtml(nt, s.source_type) + '</td>' +
          '<td class="py-3.5 px-4 font-mono text-xs text-[#4f645a]">' + chunks + ' chunks</td>' +
          '<td class="py-3.5 px-4">' + statusBadgeHtml(s.status) + '</td>' +
          '<td class="py-3.5 px-4 font-mono text-xs text-[#4f645a]">' + AppUI.formatDate(s.created_at) + '</td>' +
          '<td class="py-3.5 px-4 text-right space-x-2">' +
            '<button type="button" class="btn-inspect-source text-xs font-semibold text-[#2b6579] hover:underline" data-id="' + AppUI.escapeHtml(s.id) + '">Inspect</button>' +
            '<button type="button" class="btn-delete-source text-xs font-semibold text-red-700 hover:underline" data-id="' + AppUI.escapeHtml(s.id) + '">Delete</button>' +
          '</td>' +
        '</tr>'
      );
    }).join('');

    $tbody.html(html);
  }

  function switchIngestionTab(tabName) {
    $('#tabContentPdf, #tabContentWeb, #tabContentYt').addClass('hidden');
    $('#tabBtnPdf, #tabBtnWeb, #tabBtnYt')
      .removeClass('bg-[#18342a] text-[#faf8f2] shadow-2xs')
      .addClass('text-[#4f645a] hover:text-[#18342a]');

    if (tabName === 'web') {
      $('#tabContentWeb').removeClass('hidden');
      $('#tabBtnWeb').addClass('bg-[#18342a] text-[#faf8f2] shadow-2xs').removeClass('text-[#4f645a] hover:text-[#18342a]');
    } else if (tabName === 'yt') {
      $('#tabContentYt').removeClass('hidden');
      $('#tabBtnYt').addClass('bg-[#18342a] text-[#faf8f2] shadow-2xs').removeClass('text-[#4f645a] hover:text-[#18342a]');
    } else {
      $('#tabContentPdf').removeClass('hidden');
      $('#tabBtnPdf').addClass('bg-[#18342a] text-[#faf8f2] shadow-2xs').removeClass('text-[#4f645a] hover:text-[#18342a]');
    }
  }

  function setCategoryFilter(category) {
    activeCategory = category;
    $('#filterAll, #filterPdf, #filterWeb, #filterVideo')
      .removeClass('bg-[#18342a] text-[#faf8f2] shadow-2xs')
      .addClass('bg-[#f5f3ec] text-[#4f645a] border border-[#e8e6dc]');

    var map = { all: '#filterAll', pdf: '#filterPdf', web: '#filterWeb', video: '#filterVideo' };
    $(map[category] || '#filterAll')
      .addClass('bg-[#18342a] text-[#faf8f2] shadow-2xs')
      .removeClass('bg-[#f5f3ec] text-[#4f645a] border border-[#e8e6dc]');

    renderSources(allSources);
  }

  function startIngestionJob() {
    if (!currentKbId) {
      AppUI.showToast('Please create or select a Knowledge Base first.', 'error');
      return;
    }

    $('#syncIcon').addClass('animate-spin');
    KnowledgeApi.triggerIngestion(currentKbId)
      .done(function (job) {
        AppUI.showToast('Ingestion job started (' + job.job_id + ').');
        pollJobStatus(job.job_id);
      })
      .fail(function (err) {
        $('#syncIcon').removeClass('animate-spin');
        AppUI.showToast(err.message || 'Failed to start ingestion.', 'error');
      });
  }

  function pollJobStatus(jobId) {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(function () {
      KnowledgeApi.getJobStatus(jobId)
        .done(function (job) {
          if (job.status === 'completed' || job.status === 'failed') {
            clearInterval(pollTimer);
            pollTimer = null;
            $('#syncIcon').removeClass('animate-spin');
            loadActiveKbDetails();
            if (job.status === 'completed') {
              AppUI.showToast('Ingestion complete! Sources indexed and ready for RAG.');
            } else {
              AppUI.showToast(job.error_message || 'Ingestion job failed.', 'error');
            }
          }
        })
        .fail(function () {
          clearInterval(pollTimer);
          pollTimer = null;
          $('#syncIcon').removeClass('animate-spin');
        });
    }, 1500);
  }

  function ensureKbSelected() {
    if (!currentKbId) {
      AppUI.showToast('Create or select a Knowledge Base first.', 'error');
      return false;
    }
    return true;
  }

  $(function () {
    loadKnowledgeBases();

    $('#kbSelector').on('change', function () {
      currentKbId = $(this).val() || '';
      AppUI.setActiveKbId(currentKbId);
      loadActiveKbDetails();
    });

    // Create / Delete KB
    $('#btnShowNewKb').on('click', function () {
      $('#newKbForm').toggleClass('hidden');
    });
    $('#btnCancelNewKb').on('click', function () {
      $('#newKbForm').addClass('hidden');
    });
    $('#btnCreateKb').on('click', function () {
      var name = ($('#newKbName').val() || '').trim();
      var desc = ($('#newKbDesc').val() || '').trim();
      if (!name) {
        AppUI.showToast('Knowledge Base name is required.', 'error');
        return;
      }
      KnowledgeApi.createKb(name, desc)
        .done(function (kb) {
          $('#newKbName, #newKbDesc').val('');
          $('#newKbForm').addClass('hidden');
          AppUI.showToast('Created Knowledge Base "' + kb.name + '".');
          loadKnowledgeBases(kb.id);
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Could not create Knowledge Base.', 'error');
        });
    });
    $('#btnDeleteKb').on('click', function () {
      if (!ensureKbSelected()) return;
      if (!window.confirm('Delete this Knowledge Base and all its sources?')) return;
      KnowledgeApi.deleteKb(currentKbId)
        .done(function () {
          AppUI.showToast('Knowledge Base deleted.');
          loadKnowledgeBases('');
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Could not delete Knowledge Base.', 'error');
        });
    });

    // Ingestion Tabs
    $('#tabBtnPdf').on('click', function () { switchIngestionTab('pdf'); });
    $('#tabBtnWeb').on('click', function () { switchIngestionTab('web'); });
    $('#tabBtnYt').on('click', function () { switchIngestionTab('yt'); });

    // File Upload
    $('#btnUploadFile').on('click', function () {
      if (!ensureKbSelected()) return;
      var input = $('#pdfFileInput')[0];
      if (!input || !input.files || !input.files.length) {
        AppUI.showToast('Please choose a PDF, DOCX, TXT, or PPTX file.', 'error');
        return;
      }
      var files = Array.prototype.slice.call(input.files);
      var $btn = $(this).prop('disabled', true).text('Uploading...');
      var uploads = files.map(function (f) { return KnowledgeApi.uploadFileSource(currentKbId, f); });

      $.when.apply($, uploads)
        .done(function () {
          AppUI.showToast(files.length + ' file(s) uploaded! Running ingestion...');
          $('#pdfFileInput').val('');
          startIngestionJob();
        })
        .fail(function (err) {
          AppUI.showToast((err && err.message) || 'File upload failed.', 'error');
        })
        .always(function () {
          $btn.prop('disabled', false).text('Upload & Index Files');
        });
    });

    // Web URL
    $('#btnAddWebUrl').on('click', function () {
      if (!ensureKbSelected()) return;
      var url = ($('#webUrlInput').val() || '').trim();
      if (!url) {
        AppUI.showToast('Please enter a website URL.', 'error');
        return;
      }
      var $btn = $(this).prop('disabled', true);
      KnowledgeApi.addUrlSource(currentKbId, url)
        .done(function () {
          $('#webUrlInput').val('');
          AppUI.showToast('Website source added! Starting ingestion...');
          startIngestionJob();
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Failed to add URL.', 'error');
        })
        .always(function () { $btn.prop('disabled', false); });
    });

    // YouTube URL
    $('#btnAddYtUrl').on('click', function () {
      if (!ensureKbSelected()) return;
      var url = ($('#ytUrlInput').val() || '').trim();
      if (!url) {
        AppUI.showToast('Please enter a YouTube video URL.', 'error');
        return;
      }
      var $btn = $(this).prop('disabled', true);
      KnowledgeApi.addYoutubeSource(currentKbId, url)
        .done(function () {
          $('#ytUrlInput').val('');
          AppUI.showToast('YouTube source added! Starting ingestion...');
          startIngestionJob();
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Failed to add YouTube URL.', 'error');
        })
        .always(function () { $btn.prop('disabled', false); });
    });

    // Re-Index & Export
    $('#btnReindexKb').on('click', startIngestionJob);
    $('#btnExportSources').on('click', function () {
      var data = {
        knowledge_base_id: currentKbId,
        sources: allSources,
        exported_at: new Date().toISOString(),
      };
      var blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url;
      a.download = 'knowledge-base-' + (currentKbId || 'export') + '.json';
      a.click();
      URL.revokeObjectURL(url);
      AppUI.showToast('Exported Knowledge Base metadata JSON.');
    });

    // Filters & Search
    $('#filterAll').on('click', function () { setCategoryFilter('all'); });
    $('#filterPdf').on('click', function () { setCategoryFilter('pdf'); });
    $('#filterWeb').on('click', function () { setCategoryFilter('web'); });
    $('#filterVideo').on('click', function () { setCategoryFilter('video'); });
    $('#tableSearchInput').on('input', function () { renderSources(allSources); });
    $('#btnResetFilters').on('click', function () {
      $('#tableSearchInput').val('');
      setCategoryFilter('all');
    });

    // Table Inspect & Delete (delegated)
    $('#sourcesTableBody').on('click', '.btn-inspect-source', function () {
      var id = $(this).data('id');
      var found = allSources.filter(function (s) { return s.id === id; })[0];
      if (!found) return;
      $('#inspectModalTitle').text(getSourceDisplayName(found));
      $('#inspectModalBadge').text((found.source_type || 'source').toUpperCase() + ' · ' + (found.chunk_count || 0) + ' chunks');
      var sourceUrlLabel = (found.source_type !== 'document' && found.source_uri) ? found.source_uri : 'Uploaded File';
      $('#inspectModalChunkText').text(
        found.error_message
          ? 'Error: ' + found.error_message
          : 'Source ID: ' + found.id + '\nStatus: ' + found.status + '\nChunks Indexed: ' + (found.chunk_count || 0) + '\nURL: ' + sourceUrlLabel
      );
      $('#inspectModal').removeClass('hidden');
    });

    $('#sourcesTableBody').on('click', '.btn-delete-source', function () {
      var id = $(this).data('id');
      if (!window.confirm('Delete this source from the Knowledge Base?')) return;
      KnowledgeApi.deleteSource(id)
        .done(function () {
          AppUI.showToast('Source deleted.');
          loadActiveKbDetails();
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Failed to delete source.', 'error');
        });
    });

    $('#btnCloseInspectModal, #btnCloseInspectModalFooter').on('click', function () {
      $('#inspectModal').addClass('hidden');
    });
  });
})(window, jQuery);
