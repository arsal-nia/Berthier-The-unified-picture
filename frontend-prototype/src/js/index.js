/**
 * Knowledge Studio — Landing Page (index.html)
 * Handles section/hash navigation, live backend health status, and feedback submission via jQuery AJAX.
 */
(function (window, $) {
  'use strict';

  function setDesktopActive($activeLink) {
    $('#mainNav a').each(function () {
      var $a = $(this);
      $a.removeClass('text-[#19352b] font-semibold').addClass('hover:text-[#18342a]');
      $a.find('.nav-indicator').remove();
    });

    if ($activeLink && $activeLink.length) {
      $activeLink.addClass('text-[#19352b] font-semibold').removeClass('hover:text-[#18342a]');
      if (!$activeLink.find('.nav-indicator').length) {
        $activeLink.append('<span class="nav-indicator absolute bottom-0 left-0 w-full h-[2px] bg-[#19352b] rounded-full"></span>');
      }
    }
  }

  function setMobileActive($activeLink) {
    $('#mobileNav a').removeClass('text-[#19352b] font-bold').addClass('hover:text-[#18342a]');
    if ($activeLink && $activeLink.length) {
      $activeLink.addClass('text-[#19352b] font-bold').removeClass('hover:text-[#18342a]');
    }
  }

  function showPublicSection(anchorId) {
    if (anchorId === 'features') {
      setDesktopActive($('#navFeatures'));
      setMobileActive($('#mNavFeatures'));
      try { window.history.replaceState(null, '', '#features'); } catch (e) {}
    } else if (anchorId === 'how-it-works') {
      setDesktopActive($('#navHowItWorks'));
      setMobileActive($('#mNavHowItWorks'));
      try { window.history.replaceState(null, '', '#how-it-works'); } catch (e) {}
    } else {
      setDesktopActive($('#navHome'));
      setMobileActive($('#mNavHome'));
      document.title = 'Knowledge Studio — RAG · SEARCH · AI';
      try { window.history.replaceState(null, '', '#home'); } catch (e) {}
    }

    if (anchorId) {
      setTimeout(function () {
        var target = document.getElementById(anchorId);
        if (target) target.scrollIntoView({ behavior: 'smooth' });
      }, 60);
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  function handleHashRoute() {
    var hash = (window.location.hash || '').toLowerCase();
    if (hash === '#features') {
      showPublicSection('features');
    } else if (hash === '#how-it-works') {
      showPublicSection('how-it-works');
    } else {
      showPublicSection();
    }
  }

  $(function () {
    $(window).on('hashchange', handleHashRoute);

    $('#navHome, #mNavHome').on('click', function (e) {
      e.preventDefault();
      showPublicSection();
    });
    $('#navFeatures, #mNavFeatures').on('click', function (e) {
      e.preventDefault();
      showPublicSection('features');
    });
    $('#navHowItWorks, #mNavHowItWorks').on('click', function (e) {
      e.preventDefault();
      showPublicSection('how-it-works');
    });

    handleHashRoute();
  });
})(window, jQuery);
