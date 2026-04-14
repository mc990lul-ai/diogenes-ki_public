/* ── Besuch im Amphitheater ─────────────────────────────────────────────── */

const chatMessages   = document.getElementById('chat-messages');
const chatInput      = document.getElementById('chat-input');
const btnSend        = document.getElementById('btn-send');
const btnReset       = document.getElementById('btn-reset');
const diogenesBubble = document.getElementById('diogenes-bubble');
const bubbleText     = document.getElementById('bubble-text');

let bubbleTimer = null;

// ── Message rendering ────────────────────────────────────────────────────────

function addMessage(role, text) {
  const wrap   = document.createElement('div');
  wrap.className = `msg msg-${role}`;
  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  avatar.textContent = role === 'sokrates' ? 'Σ' : 'Du';
  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  bubble.textContent = text;
  wrap.appendChild(avatar);
  wrap.appendChild(bubble);
  chatMessages.appendChild(wrap);
  scrollBottom();
  return bubble;
}

function addDiogenesMessage(text) {
  const wrap   = document.createElement('div');
  wrap.className = 'msg msg-diogenes';
  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  avatar.textContent = 'Δ';
  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  const label = document.createElement('span');
  label.className = 'msg-diogenes-label';
  label.textContent = 'Diogenes ruft dazwischen:';
  bubble.appendChild(label);
  bubble.appendChild(document.createTextNode(text));
  wrap.appendChild(avatar);
  wrap.appendChild(bubble);
  chatMessages.appendChild(wrap);
  scrollBottom();
}

function addTypingIndicator() {
  const wrap   = document.createElement('div');
  wrap.className = 'msg msg-sokrates';
  wrap.id = 'typing-indicator';
  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  avatar.textContent = 'Σ';
  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  bubble.innerHTML = `<span class="typing-dot"></span>
                      <span class="typing-dot"></span>
                      <span class="typing-dot"></span>`;
  wrap.appendChild(avatar);
  wrap.appendChild(bubble);
  chatMessages.appendChild(wrap);
  scrollBottom();
  return wrap;
}

function removeTypingIndicator() {
  const el = document.getElementById('typing-indicator');
  if (el) el.remove();
}

function scrollBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

// ── Diogenes popup bubble (below logo) ───────────────────────────────────────

function showDiogenes(text) {
  if (bubbleTimer) clearTimeout(bubbleTimer);
  bubbleText.textContent = text;
  diogenesBubble.classList.remove('hidden');
  // Restart animation
  diogenesBubble.style.animation = 'none';
  diogenesBubble.offsetHeight;
  diogenesBubble.style.animation = '';
  // Auto-dismiss after 28 seconds
  bubbleTimer = setTimeout(() => diogenesBubble.classList.add('hidden'), 28000);
}

// ── SSE streaming ─────────────────────────────────────────────────────────────
// Pipeline (faithful to chat_with_diogenes):
//  Step 1 — check ambiguity of user input → Diogenes interrupts if found
//  Step 2 — stream Sokrates response
//  Step 3 — check ambiguity of Sokrates response → Diogenes interrupts if found

async function sendMessage() {
  const text = chatInput.value.trim();
  if (!text) return;

  chatInput.value = '';
  chatInput.style.height = 'auto';
  btnSend.disabled = true;

  addMessage('user', text);
  const typing = addTypingIndicator();
  let sokratesBubble = null;

  try {
    const response = await fetch('/api/chat/stream', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ message: text }),
    });

    const reader  = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer    = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop();

      for (const part of parts) {
        if (!part.startsWith('data: ')) continue;
        let evt;
        try { evt = JSON.parse(part.slice(6)); } catch { continue; }

        if (evt.type === 'diogenes') {
          // Step 1 or 3: Diogenes interrupts — both in-chat and as popup
          addDiogenesMessage(evt.text);
          showDiogenes(evt.text);

        } else if (evt.type === 'sokrates') {
          // Step 2: stream Sokrates token by token
          if (!sokratesBubble) {
            removeTypingIndicator();
            const wrap   = document.createElement('div');
            wrap.className = 'msg msg-sokrates';
            const avatar = document.createElement('div');
            avatar.className = 'msg-avatar';
            avatar.textContent = 'Σ';
            sokratesBubble = document.createElement('div');
            sokratesBubble.className = 'msg-bubble';
            wrap.appendChild(avatar);
            wrap.appendChild(sokratesBubble);
            chatMessages.appendChild(wrap);
          }
          sokratesBubble.textContent += evt.text;
          scrollBottom();

        } else if (evt.type === 'done') {
          removeTypingIndicator();

        } else if (evt.type === 'error') {
          removeTypingIndicator();
          addMessage('sokrates', '(Fehler: ' + evt.text + ')');
        }
      }
    }

  } catch (e) {
    removeTypingIndicator();
    addMessage('sokrates', '(Verbindungsfehler: ' + e.message + ')');
  } finally {
    btnSend.disabled = false;
    chatInput.focus();
  }
}

// ── Reset ────────────────────────────────────────────────────────────────────

async function resetChat() {
  if (!confirm('Gespräch wirklich neu beginnen?')) return;
  await fetch('/api/chat/reset', { method: 'POST' });
  chatMessages.innerHTML = `
    <div class="msg msg-sokrates">
      <div class="msg-avatar">Σ</div>
      <div class="msg-bubble">
        Sei gegrüßt, Fremder. Was bewegt dich, heute das Amphitheater aufzusuchen?
      </div>
    </div>`;
  diogenesBubble.classList.add('hidden');
  if (bubbleTimer) clearTimeout(bubbleTimer);
}

// ── Event listeners ──────────────────────────────────────────────────────────

btnSend.addEventListener('click', sendMessage);
btnReset.addEventListener('click', resetChat);

chatInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

chatInput.addEventListener('input', () => {
  chatInput.style.height = 'auto';
  chatInput.style.height = Math.min(chatInput.scrollHeight, 160) + 'px';
});
