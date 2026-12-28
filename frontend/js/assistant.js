/* FashionForge AI — Integrated AI Fashion Assistant (LLM bridge with honest domain-engine fallback). */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var SESSION = 'studio-main';
  var state = { busy: false, initialized: false, historyLoaded: false };

  function openDrawer(force) {
    var d = document.getElementById('ff-assistant-drawer');
    if (!d) return;
    var open = force !== undefined ? force : !d.classList.contains('open');
    d.classList.toggle('open', open);
    if (open) {
      loadHistoryOnce();
      var inp = document.getElementById('ff-assistant-input');
      if (inp) setTimeout(function () { inp.focus(); }, 120);
    }
  }

  function appendMessage(role, content, meta) {
    var box = document.getElementById('ff-assistant-messages');
    if (!box) return;
    var div = document.createElement('div');
    div.className = 'ff-msg ' + (role === 'user' ? 'user' : 'assistant');
    var textNode = document.createElement('div');
    textNode.textContent = content || '';
    div.appendChild(textNode);
    if (role === 'assistant' && meta) {
      var tag = document.createElement('div');
      tag.className = 'ff-msg-engine';
      tag.textContent = meta.used_llm
        ? ('LLM: ' + (meta.engine || '') + (meta.model ? ' / ' + meta.model : ''))
        : ('Local domain engine: ' + (meta.model || meta.engine || 'local-fashion-rules-v1') + (meta.fallback_reason ? ' · ' + meta.fallback_reason : ''));
      div.appendChild(tag);
    }
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
    return div;
  }

  function renderSuggestions(suggestions) {
    var box = document.getElementById('ff-assistant-chips');
    if (!box) return;
    var defaults = [
      'What fabric suits this design?',
      'Suggest a color palette harmony',
      'How do I adjust waist fit?',
      'Style this into a full outfit',
      'Explain this tech pack',
      'Write an editorial description'
    ];
    var list = (suggestions && suggestions.length ? suggestions : defaults).slice(0, 5);
    box.innerHTML = list.map(function (s, i) {
      return '<button class="ff-chip" style="font-size:11px;padding:4px 8px" data-sg="' + i + '">' + FF.esc(s) + '</button>';
    }).join('');
    box.querySelectorAll('[data-sg]').forEach(function (b) {
      b.onclick = function () { send(list[Number(b.getAttribute('data-sg'))]); };
    });
  }

  async function loadHistoryOnce(force) {
    if (state.historyLoaded && !force) return;
    state.historyLoaded = true;
    var box = document.getElementById('ff-assistant-messages');
    try {
      var r = await FF.api.get('/assistant/history', { session_id: SESSION });
      if (box) box.innerHTML = '';
      var msgs = (r && r.messages) || [];
      if (!msgs.length) {
        appendMessage('assistant', 'Welcome to your FashionForge atelier. I can advise on fabrics, silhouettes and fit adjustments, color harmonies, garment construction, capsule planning and tech packs.\n\nSelect a design in Collections or generate a concept, then ask me about it. When a local or cloud LLM is available via Sentinel it is used transparently; otherwise I use the built-in textile/design knowledge engine.');
      } else {
        msgs.forEach(function (m) {
          appendMessage(m.role, m.content, { used_llm: m.engine && m.engine !== 'local-fashion-rules-v1', engine: m.engine, model: m.model });
        });
      }
    } catch (e) {
      if (box && !box.children.length) appendMessage('assistant', 'Assistant history could not be loaded yet: ' + e.message);
    }
    renderSuggestions();
  }

  async function send(textOverride) {
    if (state.busy) return;
    var inp = document.getElementById('ff-assistant-input');
    var text = String(textOverride !== undefined ? textOverride : (inp ? inp.value : '')).trim();
    if (!text) return;
    if (inp) inp.value = '';
    state.busy = true;
    var sendBtn = document.getElementById('ff-assistant-send');
    if (sendBtn) sendBtn.disabled = true;
    appendMessage('user', text);
    var thinking = appendMessage('assistant', 'Thinking...');
    var active = FF.state.activeDesign ? FF.state.activeDesign() : null;
    try {
      var r = await FF.api.post('/assistant/chat', {
        message: text,
        design_id: active && active.id ? active.id : null,
        session_id: SESSION
      });
      if (thinking && thinking.parentNode) thinking.parentNode.removeChild(thinking);
      appendMessage('assistant', r.reply || '', r);
      renderSuggestions(r.suggestions || []);
      var badge = document.getElementById('ff-assistant-engine');
      if (badge) {
        badge.textContent = r.used_llm ? ('LLM · ' + (r.engine || r.model || 'connected')) : 'Domain engine · local-fashion-rules-v1';
        badge.className = 'ff-badge ' + (r.used_llm ? 'ok' : 'info');
      }
      if (Array.isArray(r.related_fabrics) && r.related_fabrics.length) {
        var names = r.related_fabrics.map(function (f) { return f.name || f.fabric_name || f; }).filter(Boolean).slice(0, 3);
        if (names.length) appendMessage('assistant', 'Related fabrics from library: ' + names.join(' · '), { used_llm: false, model: 'library-match' });
      }
    } catch (e) {
      if (thinking && thinking.parentNode) thinking.parentNode.removeChild(thinking);
      appendMessage('assistant', 'Could not reach the assistant service: ' + e.message);
    } finally {
      state.busy = false;
      if (sendBtn) sendBtn.disabled = false;
    }
  }

  FF.Assistant = {
    init: function () {
      if (state.initialized) return;
      state.initialized = true;
      var toggle = document.getElementById('ff-toggle-assistant');
      if (toggle) toggle.onclick = function () { openDrawer(); };
      var close = document.getElementById('ff-assistant-close');
      if (close) close.onclick = function () { openDrawer(false); };
      var sendBtn = document.getElementById('ff-assistant-send');
      if (sendBtn) sendBtn.onclick = function () { send(); };
      var inp = document.getElementById('ff-assistant-input');
      if (inp) inp.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
      });
      renderSuggestions();
      FF.state.on('design:selected', function (d) {
        var badge = document.getElementById('ff-assistant-engine');
        if (d && badge) badge.title = 'Context design: ' + d.name;
      });
    },
    open: function () { openDrawer(true); },
    ask: function (q) { openDrawer(true); setTimeout(function () { send(q); }, 150); }
  };
})();
