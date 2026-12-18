/**
 * Knowledge Studio — Shared UI Utilities
 * Provides HTML escaping, active KB/answer state helpers, and toast notifications.
 */
(function (window, $) {
  'use strict';

  var KB_STORAGE_KEY = 'ks_active_kb_id';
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

    initAuthNavbar: function () {
      if (!window.KnowledgeApi || !window.KnowledgeApi.getCurrentUser) return;

      var $protectedLinks = $('#navKb, #navChat, #navFeedback, #mNavKb, #mNavChat, #mNavFeedback');
      var $navActions = $('#navActions');

      window.KnowledgeApi.getCurrentUser()
        .done(function (user) {
          window.AppUI.currentUser = user;
          $protectedLinks.removeClass('hidden');

          if ($navActions.length) {
            var safeName = window.AppUI.escapeHtml(user.username || 'User');
            $navActions.html(
              '<span class="hidden sm:inline-flex items-center gap-2 px-3.5 py-2 rounded-full bg-[#e5efe9] border border-[#cce1d5] text-xs font-semibold text-[#18342a]">' +
                '<span class="w-2 h-2 rounded-full bg-[#4e886d]"></span>' +
                'Hi, ' + safeName +
              '</span>' +
              '<button id="btnLogout" type="button" class="bg-[#244238] hover:bg-[#183229] text-white text-sm font-medium px-5 py-2.5 rounded-full shadow-sm hover:shadow transition-all duration-200">' +
                'Logout' +
              '</button>'
            );

            $('#btnLogout').on('click', function () {
              window.KnowledgeApi.logout().always(function () {
                window.location.href = 'login.html';
              });
            });
          }
        })
        .fail(function () {
          window.AppUI.currentUser = null;
          $protectedLinks.addClass('hidden');

          if ($navActions.length) {
            $navActions.html(
              '<a href="login.html" class="text-sm font-semibold text-[#244238] hover:text-[#18342a] transition-colors px-3 py-2">' +
                'Login' +
              '</a>' +
              '<a href="login.html?tab=signup" class="bg-[#244238] hover:bg-[#183229] text-white text-sm font-medium px-5 py-2.5 rounded-full shadow-sm hover:shadow transition-all duration-200">' +
                'Sign Up' +
              '</a>'
            );
          }
        });
    },
  };

  $(function () {
    window.AppUI.initAuthNavbar();
  });
})(window, jQuery);
