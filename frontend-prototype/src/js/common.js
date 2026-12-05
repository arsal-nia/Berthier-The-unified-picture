/**
 * Knowledge Studio — Shared UI Utilities
 * Provides HTML escaping, active KB/answer state helpers, and toast notifications.
 */
(function (window, $) {
  'use strict';

  var KB_STORAGE_KEY = 'ks_active_kb_id';
  var LAST_ANSWER_KEY = 'ks_last_answer_id';
  var toastTimer = null;

  window.AppUI = {
    escapeHtml: function (value) {
      if (value === null || value === undefined) return '';
      return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    },

    getActiveKbId: function () {
      return window.localStorage.getItem(KB_STORAGE_KEY) || '';
    },

    setActiveKbId: function (kbId) {
      if (kbId) {
        window.localStorage.setItem(KB_STORAGE_KEY, kbId);
      } else {
        window.localStorage.removeItem(KB_STORAGE_KEY);
      }
    },

    getLastAnswerId: function () {
      return window.localStorage.getItem(LAST_ANSWER_KEY) || '';
    },

    setLastAnswerId: function (answerId) {
      if (answerId) {
        window.localStorage.setItem(LAST_ANSWER_KEY, answerId);
      }
    },

    formatDate: function (isoString) {
      if (!isoString) return '—';
      var d = new Date(isoString);
      if (isNaN(d.getTime())) return isoString;
      return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
    },

    showToast: function (message, variant) {
      var $toast = $('#toastNotification');
      var $msg = $('#toastMessage');

      if (!$toast.length) {
        $toast = $(
          '<div id="toastNotification" class="fixed bottom-6 right-6 z-50 flex items-center gap-3 bg-[#18342a] text-[#faf8f2] px-5 py-3.5 rounded-2xl shadow-float border border-[#315746] transition-all duration-200">' +
            '<span class="w-2.5 h-2.5 rounded-full bg-[#73a78d]" id="toastDot"></span>' +
            '<span id="toastMessage" class="text-xs sm:text-sm font-medium"></span>' +
          '</div>'
        ).appendTo('body');
        $msg = $('#toastMessage');
      }

      var $dot = $toast.find('#toastDot');
      if (variant === 'error') {
        $dot.removeClass('bg-[#73a78d]').addClass('bg-red-400');
      } else {
        $dot.removeClass('bg-red-400').addClass('bg-[#73a78d]');
      }

      $msg.text(message);
      $toast.removeClass('hidden translate-y-3 opacity-0');

      if (toastTimer) clearTimeout(toastTimer);
      toastTimer = setTimeout(function () {
        $toast.addClass('translate-y-3 opacity-0');
        setTimeout(function () {
          $toast.addClass('hidden');
        }, 200);
      }, 3800);
    },
  };
})(window, jQuery);
