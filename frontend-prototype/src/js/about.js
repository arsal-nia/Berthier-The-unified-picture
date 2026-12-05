/**
 * Knowledge Studio — About Page (about.html)
 * Handles live platform stats via jQuery AJAX.
 */
(function (window, $) {
  'use strict';

  $(function () {
    var $modal = $('#comsatsTeamModal');
    if (!$modal.length) return;

    function openModal() {
      $modal.removeClass('hidden').attr('aria-hidden', 'false');
    }

    function closeModal() {
      $modal.addClass('hidden').attr('aria-hidden', 'true');
    }

    $(document).on('click', '[data-modal-open="comsatsTeamModal"]', openModal);
    $(document).on('click', '[data-modal-close="comsatsTeamModal"]', closeModal);

    $modal.on('click', function (e) {
      if (e.target === this) closeModal();
    });

    $(document).on('keydown', function (e) {
      if (e.key === 'Escape' && !$modal.hasClass('hidden')) closeModal();
    });
  });
})(window, jQuery);
