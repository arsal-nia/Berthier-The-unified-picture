/**
 * Knowledge Studio — Feedback Page (feedback.html)
 * Submits feedback and updates the Community Feedback Ledger via jQuery $.ajax.
 */
(function (window, $) {
  'use strict';

  function renderFeedbackRows(items) {
    var $tbody = $('#feedbackLedgerBody');
    if (!$tbody.length || !items || !items.length) return;

    var rowsHtml = items.map(function (item) {
      var rating = Math.max(1, Math.min(5, parseInt(item.rating, 10) || 5));
      var stars = '★★★★★'.slice(0, rating) + '☆☆☆☆☆'.slice(0, 5 - rating);
      return (
        '<tr>' +
          '<td class="py-3.5 px-4 font-semibold text-[#18342a]">' + AppUI.escapeHtml(item.name) + '</td>' +
          '<td class="py-3.5 px-4"><span class="bg-[#e5efe9] text-[#284638] px-2.5 py-1 rounded-full text-[10px] font-semibold">' + AppUI.escapeHtml(item.category) + '</span></td>' +
          '<td class="py-3.5 px-4 text-amber-500 font-bold">' + stars + ' (' + rating + '/5)</td>' +
          '<td class="py-3.5 px-4 text-[#556960]">' + AppUI.escapeHtml(item.message) + '</td>' +
          '<td class="py-3.5 px-4 text-right"><span class="bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded text-[10px] font-semibold">Saved</span></td>' +
        '</tr>'
      );
    }).join('');

    $tbody.prepend(rowsHtml);
  }

  function loadFeedback() {
    KnowledgeApi.listFeedback().done(function (items) {
      if (items && items.length) {
        $('#feedbackLedgerBody tr[data-dynamic="true"]').remove();
        var $rows = $(items.map(function (item) {
          var rating = Math.max(1, Math.min(5, parseInt(item.rating, 10) || 5));
          var stars = '★★★★★'.slice(0, rating) + '☆☆☆☆☆'.slice(0, 5 - rating);
          return (
            '<tr data-dynamic="true">' +
              '<td class="py-3.5 px-4 font-semibold text-[#18342a]">' + AppUI.escapeHtml(item.name) + '</td>' +
              '<td class="py-3.5 px-4"><span class="bg-[#e5efe9] text-[#284638] px-2.5 py-1 rounded-full text-[10px] font-semibold">' + AppUI.escapeHtml(item.category) + '</span></td>' +
              '<td class="py-3.5 px-4 text-amber-500 font-bold">' + stars + ' (' + rating + '/5)</td>' +
              '<td class="py-3.5 px-4 text-[#556960]">' + AppUI.escapeHtml(item.message) + '</td>' +
              '<td class="py-3.5 px-4 text-right"><span class="bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded text-[10px] font-semibold">Saved</span></td>' +
            '</tr>'
          );
        }).join(''));
        $('#feedbackLedgerBody').prepend($rows);
      }
    });
  }

  $(function () {
    loadFeedback();

    $('#feedbackForm').on('submit', function (e) {
      e.preventDefault();
      var $form = $(this);
      var $btn = $form.find('button[type="submit"]');
      var originalHtml = $btn.html();

      var payload = {
        name: ($('#fbName').val() || '').trim(),
        email: ($('#fbEmail').val() || '').trim() || null,
        category: $('#fbCategory').val() || 'RAG Grounding Accuracy',
        rating: parseInt($('input[name="rating"]:checked').val() || '5', 10),
        message: ($('#fbComment').val() || '').trim(),
      };

      if (!payload.name || !payload.message) {
        AppUI.showToast('Please enter your name and review comments.', 'error');
        return;
      }

      $btn.prop('disabled', true).text('Submitting...');

      KnowledgeApi.submitFeedback(payload)
        .done(function (saved) {
          AppUI.showToast('Thank you! Your feedback has been saved.');
          $form[0].reset();
          renderFeedbackRows([saved]);
        })
        .fail(function (err) {
          AppUI.showToast(err.message || 'Failed to submit feedback.', 'error');
        })
        .always(function () {
          $btn.prop('disabled', false).html(originalHtml);
        });
    });
  });
})(window, jQuery);
