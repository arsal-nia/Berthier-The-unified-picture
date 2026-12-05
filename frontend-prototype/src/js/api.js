/**
 * Knowledge Studio — jQuery AJAX API Client
 * Wraps all FastAPI /api/v1 endpoints using $.ajax.
 */
(function (window, $) {
  'use strict';

  var API_BASE = '/api/v1';

  function extractError(xhr) {
    if (xhr && xhr.responseJSON && xhr.responseJSON.detail) {
      var detail = xhr.responseJSON.detail;
      if (typeof detail === 'string') return detail;
      if (Array.isArray(detail) && detail.length && detail[0].msg) return detail[0].msg;
    }
    return (xhr && xhr.statusText) ? xhr.statusText : 'Request failed';
  }

  function request(options) {
    var deferred = $.Deferred();
    $.ajax($.extend({
      dataType: 'json',
      contentType: 'application/json',
    }, options))
      .done(function (data) {
        deferred.resolve(data);
      })
      .fail(function (xhr) {
        deferred.reject(new Error(extractError(xhr)));
      });
    return deferred.promise();
  }

  window.KnowledgeApi = {
    health: function () {
      return request({ url: '/health', method: 'GET' });
    },

    // Knowledge Bases
    listKbs: function () {
      return request({ url: API_BASE + '/knowledge-bases', method: 'GET' });
    },
    createKb: function (name, description) {
      return request({
        url: API_BASE + '/knowledge-bases',
        method: 'POST',
        data: JSON.stringify({ name: name, description: description || '' }),
      });
    },
    getKb: function (kbId) {
      return request({ url: API_BASE + '/knowledge-bases/' + encodeURIComponent(kbId), method: 'GET' });
    },
    deleteKb: function (kbId) {
      return request({ url: API_BASE + '/knowledge-bases/' + encodeURIComponent(kbId), method: 'DELETE' });
    },

    // Sources & Ingestion
    listSources: function (kbId) {
      return request({ url: API_BASE + '/knowledge-bases/' + encodeURIComponent(kbId) + '/sources', method: 'GET' });
    },
    uploadFileSource: function (kbId, file) {
      var formData = new FormData();
      formData.append('file', file);
      return request({
        url: API_BASE + '/knowledge-bases/' + encodeURIComponent(kbId) + '/sources/files',
        method: 'POST',
        data: formData,
        processData: false,
        contentType: false,
      });
    },
    addUrlSource: function (kbId, url) {
      return request({
        url: API_BASE + '/knowledge-bases/' + encodeURIComponent(kbId) + '/sources/url',
        method: 'POST',
        data: JSON.stringify({ url: url }),
      });
    },
    addYoutubeSource: function (kbId, url) {
      return request({
        url: API_BASE + '/knowledge-bases/' + encodeURIComponent(kbId) + '/sources/youtube',
        method: 'POST',
        data: JSON.stringify({ url: url }),
      });
    },
    deleteSource: function (sourceId) {
      return request({ url: API_BASE + '/sources/' + encodeURIComponent(sourceId), method: 'DELETE' });
    },
    triggerIngestion: function (kbId) {
      return request({
        url: API_BASE + '/knowledge-bases/' + encodeURIComponent(kbId) + '/ingestion-jobs',
        method: 'POST',
      });
    },
    getJobStatus: function (jobId) {
      return request({ url: API_BASE + '/jobs/' + encodeURIComponent(jobId), method: 'GET' });
    },

    // Chat & Conversations
    listConversations: function (kbId) {
      var qs = kbId ? '?knowledge_base_id=' + encodeURIComponent(kbId) : '';
      return request({ url: API_BASE + '/conversations' + qs, method: 'GET' });
    },
    createConversation: function (kbId, title) {
      return request({
        url: API_BASE + '/conversations',
        method: 'POST',
        data: JSON.stringify({ knowledge_base_id: kbId, title: title || 'New Conversation' }),
      });
    },
    getConversationMessages: function (convId) {
      return request({ url: API_BASE + '/conversations/' + encodeURIComponent(convId), method: 'GET' });
    },
    deleteConversation: function (convId) {
      return request({ url: API_BASE + '/conversations/' + encodeURIComponent(convId), method: 'DELETE' });
    },
    chatQuery: function (payload) {
      return request({
        url: API_BASE + '/chat/query',
        method: 'POST',
        data: JSON.stringify(payload),
      });
    },

    // Evaluations
    evaluateAnswer: function (payload) {
      return request({
        url: API_BASE + '/evaluations',
        method: 'POST',
        data: JSON.stringify(payload),
      });
    },
    getEvaluation: function (evalId) {
      return request({ url: API_BASE + '/evaluations/' + encodeURIComponent(evalId), method: 'GET' });
    },
    getAnswerEvaluation: function (answerId) {
      return request({ url: API_BASE + '/answers/' + encodeURIComponent(answerId) + '/evaluation', method: 'GET' });
    },

    // Feedback
    submitFeedback: function (payload) {
      return request({
        url: API_BASE + '/feedback',
        method: 'POST',
        data: JSON.stringify(payload),
      });
    },
    listFeedback: function () {
      return request({ url: API_BASE + '/feedback', method: 'GET' });
    },
  };
})(window, jQuery);
