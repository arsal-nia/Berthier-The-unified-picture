/**
 * Knowledge Studio — Login & Sign Up Page (login.html)
 * Handles user registration and session login via jQuery AJAX.
 */
(function (window, $) {
  'use strict';

  var ALLOWED_NEXT_PAGES = {
    'knowledge-base.html': true,
    'chat.html': true,
    'feedback.html': true,
    'index.html': true,
    'about.html': true,
  };

  function getQueryParam(name) {
    var params = new URLSearchParams(window.location.search);
    return params.get(name) || '';
  }

  function getRedirectTarget() {
    var next = getQueryParam('next');
    if (next && ALLOWED_NEXT_PAGES[next]) {
      return next;
    }
    return 'knowledge-base.html';
  }

  function showAlert(message, isError) {
    var $alert = $('#authAlert');
    $alert
      .removeClass('hidden bg-red-50 border-red-200 text-red-700 bg-[#e5efe9] border-[#cce1d5] text-[#18342a]')
      .addClass(
        isError
          ? 'bg-red-50 border-red-200 text-red-700'
          : 'bg-[#e5efe9] border-[#cce1d5] text-[#18342a]'
      )
      .text(message);
  }

  function clearAlert() {
    $('#authAlert').addClass('hidden').text('');
  }

  function switchTab(mode) {
    clearAlert();
    if (mode === 'signup') {
      $('#tabSignup').addClass('bg-[#244238] text-white shadow-sm').removeClass('text-[#4f645a]');
      $('#tabLogin').removeClass('bg-[#244238] text-white shadow-sm').addClass('text-[#4f645a]');
      $('#loginForm').addClass('hidden');
      $('#signupForm').removeClass('hidden');
      $('#authHeading').text('Create an Account');
      $('#authSubtitle').text('Sign up to unlock Knowledge Base, Chat Studio, and Feedback.');
    } else {
      $('#tabLogin').addClass('bg-[#244238] text-white shadow-sm').removeClass('text-[#4f645a]');
      $('#tabSignup').removeClass('bg-[#244238] text-white shadow-sm').addClass('text-[#4f645a]');
      $('#signupForm').addClass('hidden');
      $('#loginForm').removeClass('hidden');
      $('#authHeading').text('Welcome Back');
      $('#authSubtitle').text('Log in to access Knowledge Base, Chat Studio, and Feedback.');
    }
  }

  $(function () {
    if (getQueryParam('tab') === 'signup') {
      switchTab('signup');
    }

    $('#tabLogin').on('click', function () {
      switchTab('login');
    });

    $('#tabSignup').on('click', function () {
      switchTab('signup');
    });

    $('#loginForm').on('submit', function (e) {
      e.preventDefault();
      clearAlert();

      var username = ($('#loginUsername').val() || '').trim();
      var password = $('#loginPassword').val() || '';

      if (!username || !password) {
        showAlert('Please enter both username and password.', true);
        return;
      }

      var $btn = $('#btnLoginSubmit').prop('disabled', true).text('Logging in...');
      window.KnowledgeApi.login(username, password)
        .done(function () {
          window.location.href = getRedirectTarget();
        })
        .fail(function (err) {
          showAlert(err.message || 'Invalid username or password.', true);
        })
        .always(function () {
          $btn.prop('disabled', false).text('Log In');
        });
    });

    $('#signupForm').on('submit', function (e) {
      e.preventDefault();
      clearAlert();

      var username = ($('#signupUsername').val() || '').trim();
      var password = $('#signupPassword').val() || '';
      var confirmPassword = $('#signupConfirm').val() || '';

      if (!username || !password) {
        showAlert('Username and password are required.', true);
        return;
      }
      if (password !== confirmPassword) {
        showAlert('Passwords do not match.', true);
        return;
      }

      var $btn = $('#btnSignupSubmit').prop('disabled', true).text('Creating account...');
      window.KnowledgeApi.signup(username, password)
        .done(function () {
          switchTab('login');
          $('#loginUsername').val(username);
          $('#loginPassword').val('').focus();
          showAlert('Account created successfully! Please log in with your credentials.', false);
        })
        .fail(function (err) {
          showAlert(err.message || 'Could not create account.', true);
        })
        .always(function () {
          $btn.prop('disabled', false).text('Create Account');
        });
    });
  });
})(window, jQuery);
