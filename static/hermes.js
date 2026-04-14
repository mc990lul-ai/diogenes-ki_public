/* ── Die Prüfung des Hermes ─────────────────────────────────────────────── */

const $  = id => document.getElementById(id);
const qs = sel => document.querySelector(sel);

const startScreen  = $('start-screen');
const loadScreen   = $('loading-screen');
const quizScreen   = $('quiz-screen');
const resultScreen = $('result-screen');

const btnStart   = $('btn-start');
const btnReal    = $('btn-real');
const btnFake    = $('btn-fake');
const btnNext    = $('btn-next');
const btnRestart = $('btn-restart');

const quoteText  = $('quote-text');
const quoteAttr  = $('quote-attr');
const roundLabel = $('round-label');
const progressBar = $('progress-bar');
const feedbackArea = $('feedback-area');

let state = { current: 0, total: 5, answered: false };

function show(el)  { el.classList.remove('hidden'); }
function hide(el)  { el.classList.add('hidden'); }

function setProgress(current, total) {
  progressBar.style.width = `${(current / total) * 100}%`;
  roundLabel.textContent  = `Runde ${current + 1} von ${total}`;
}

function showQuote(quote) {
  quoteText.textContent = quote.text;
  quoteAttr.textContent = quote.attribution;
  feedbackArea.innerHTML = '';
  hide(btnNext);
  show($('answer-buttons'));
  btnReal.disabled = false;
  btnFake.disabled = false;
}

async function startGame() {
  hide(startScreen);
  show(loadScreen);

  try {
    const res  = await fetch('/api/start-game', { method: 'POST' });
    const data = await res.json();

    state = { current: 0, total: data.total, answered: false };

    hide(loadScreen);
    show(quizScreen);
    setProgress(0, state.total);
    showQuote(data.quote);

  } catch (e) {
    hide(loadScreen);
    show(startScreen);
    alert('Fehler beim Laden der Prüfung: ' + e.message);
  }
}

async function submitAnswer(choice) {
  if (state.answered) return;
  state.answered = true;
  btnReal.disabled = true;
  btnFake.disabled = true;

  try {
    const res  = await fetch('/api/answer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ choice }),
    });
    const data = await res.json();

    // Feedback
    const box = document.createElement('div');
    box.className = `feedback-box ${data.correct ? 'feedback-correct' : 'feedback-wrong'}`;
    const verdict  = data.correct ? '✓ Richtig!' : '✗ Falsch!';
    const truth    = data.was_real ? 'ein <strong>echtes Zitat</strong>' : 'eine <strong>KI-Erfindung</strong>';
    box.innerHTML  = `${verdict} – Das war ${truth}.`;
    feedbackArea.innerHTML = '';
    feedbackArea.appendChild(box);

    state.current  = data.current;
    state.answered = false;

    if (data.done) {
      // Small delay, then show result
      show(btnNext);
      btnNext.dataset.done = 'true';
      btnNext.textContent  = 'Ergebnis anzeigen →';
      state._rating = data.rating;
      state._score  = data.score;
    } else {
      show(btnNext);
      btnNext.dataset.done   = 'false';
      btnNext.textContent    = 'Weiter →';
      state._nextQuote = data.next_quote;
    }

  } catch (e) {
    alert('Fehler: ' + e.message);
  }
}

function nextRound() {
  if (btnNext.dataset.done === 'true') {
    hide(quizScreen);
    $('result-score').textContent = `${state._score} / ${state.total}`;
    $('result-name').textContent  = state._rating.name;
    $('result-desc').textContent  = state._rating.desc;
    show(resultScreen);
  } else {
    setProgress(state.current, state.total);
    showQuote(state._nextQuote);
  }
}

// ── Event listeners ──────────────────────────────────────────────────────────
btnStart.addEventListener('click',   startGame);
btnReal.addEventListener('click',    () => submitAnswer('real'));
btnFake.addEventListener('click',    () => submitAnswer('fake'));
btnNext.addEventListener('click',    nextRound);
btnRestart.addEventListener('click', () => {
  hide(resultScreen);
  show(startScreen);
});
