// ---------------------------------------------------------------
// References to page elements (ids come from index.html).
// We look them up once here and reuse the variables below.
// ---------------------------------------------------------------
const notesList = document.getElementById('notes-list');
const noteText = document.getElementById('note-text');
const noteDate = document.getElementById('note-date');
const saveBtn = document.getElementById('save-btn');
const newNoteBtn = document.getElementById('new-note-btn');
const errorMessage = document.getElementById('error-message');
const loadMoreBtn = document.getElementById('load-more-btn');
const confirmDialog = document.getElementById('confirm-dialog');
const confirmText = document.getElementById('confirm-text');
const confirmCancelBtn = document.getElementById('confirm-cancel-btn');
const confirmDeleteBtn = document.getElementById('confirm-delete-btn');

const questionInput = document.getElementById('question-input');
const askBtn = document.getElementById('ask-btn');
const chat = document.getElementById('chat');
const demoControls = document.getElementById('demo-controls');
const demoBtn = document.getElementById('demo-btn');
const demoBtnText = document.getElementById('demo-btn-text');
const dashboardLink = document.getElementById('dashboard-link');
const demoIconPath = document.getElementById('demo-icon-path');

// How many notes one request asks for (the API allows 1 to 100).
const PAGE_SIZE = 30;

// ---------------------------------------------------------------
// State: the only three things the app "knows".
// notes      - the notes loaded so far (pages from GET /api/notes)
// selectedId - id of the opened note, null means "writing a new one"
// hasMore    - true while the server may have more notes to load
// The screen is always built from these variables.
// ---------------------------------------------------------------
let notes = [];
// the text of the opened note as it is saved on the server ('' for a new note);
// Save works only when the field differs from it, so it is gray until the user changes something
let savedText = '';
let selectedId = null;
// id of the note the confirmation window asks about (a note can be deleted without opening it)
let pendingDeleteId = null;

// The trash icon of the Delete button in the list: static markup of ours, never the text of a note
const TRASH_ICON =
  '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">' +
  '<path d="M2.5 4h11M6 4V2.5h4V4M4 4l.7 9h6.6L12 4M6.5 6.5v4.5M9.5 6.5v4.5" ' +
  'stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" fill="none"/>' +
  '</svg>';
let hasMore = false;

/*
 * showError
 * Puts a message under the text field (red text, see style.css).
 * Used for errors from the API ({"detail": "..."}) and network failures.
 */
function showError(message) {
  errorMessage.textContent = message;
}

/*
 * clearError
 * Removes the message. Called before every new action so that an old
 * error does not stay on the screen.
 */
function clearError() {
  errorMessage.textContent = '';
}

/*
 * readError
 * Takes the text of an error from a failed response. The API answers
 * with {"detail": "..."}; if the body is not JSON at all (for example
 * a 502 page from Nginx), a short message with the status is used.
 */
async function readError(response) {
  try {
    const data = await response.json();
    return data.detail || 'Something went wrong';
  } catch {
    return 'Request failed: ' + response.status;
  }
}

/*
 * updateSaveButton
 * Save is gray (disabled) until the user types something: while the field is empty,
 * or still holds exactly the saved text of the opened note.
 */
function updateSaveButton() {
  const textInField = noteText.value;

  saveBtn.disabled = textInField === '' || textInField === savedText;
}

/*
 * parseDate
 * Turns the created_at string from the API into a JS Date.
 * Postgres returns "2026-10-17 18:02:44.048033": UTC time without a
 * zone. We cut the microseconds, replace the space with "T" (ISO
 * format) and add "Z" ("this is UTC"). Without "Z" the browser would
 * treat the time as local and shift it by the timezone offset.
 */
function parseDate(createdAt) {
  return new Date(createdAt.slice(0, 19).replace(' ', 'T') + 'Z');
}

/*
 * getTitle
 * The API has no "title" field, so the title is the first line of the
 * text (like in Apple Notes). If that line is empty, show "New note".
 */
function getTitle(text) {
  return text.split('\n')[0].trim() || 'New note';
}

/*
 * renderList
 * Draws the left column from the state. It does not ask the server
 * and does not decide anything: it clears the list and builds one <li>
 * per note. The note whose id equals selectedId gets the "selected"
 * class (yellow background). Safe to call as many times as needed.
 * textContent is used (not innerHTML) so note text is never treated
 * as HTML.
 */
function renderList() {
  notesList.replaceChildren();
  // replaceChildren = clear list of already rendered notes

  for (const note of notes) {
    const item = document.createElement('li');
    item.className = 'note-item';
    if (note.id === selectedId) {
      item.classList.add('selected');
    }

    const title = document.createElement('div');
    title.className = 'note-title';
    title.textContent = getTitle(note.text);

    const meta = document.createElement('div');
    meta.className = 'note-meta';
    meta.textContent = parseDate(note.created_at).toLocaleDateString('en-GB');

    const text = document.createElement('div');
    text.className = 'note-text';
    text.append(title, meta);

    // the trash icon on the right: asks to delete this very note (stopPropagation: do not open it)
    const deleteIcon = document.createElement('button');
    deleteIcon.type = 'button';
    deleteIcon.className = 'note-delete';
    deleteIcon.title = 'Delete';
    deleteIcon.setAttribute('aria-label', 'Delete note');
    deleteIcon.innerHTML = TRASH_ICON;
    deleteIcon.addEventListener('click', (event) => {
      event.stopPropagation();
      askToDelete(note.id);
    });

    item.append(text, deleteIcon);
    item.addEventListener('click', () => selectNote(note.id));
    notesList.append(item);
  }

  // "Load more" is always on the screen; it is gray and disabled when the server has no more notes
  loadMoreBtn.disabled = !hasMore;
}

/*
 * selectNote
 * Action: the user clicked a note in the list.
 * 1) change the state (selectedId)
 * 2) fill the right side with the note; the text can be edited, and
 *    Save (PUT) and Delete are shown
 * 3) redraw the list so the highlight moves
 */
function selectNote(id) {
  const note = notes.find((n) => n.id === id);
  if (!note) return;

  selectedId = id;
  savedText = note.text;
  noteText.value = note.text;
  noteText.readOnly = false;
  noteDate.textContent = parseDate(note.created_at).toLocaleString('en-GB');
  saveBtn.hidden = false;
  updateSaveButton();
  clearError();
  renderList();
}

/*
 * startNewNote
 * Action: the "New note" button.
 * Same scheme as selectNote: selectedId becomes null, the right side
 * turns into an empty editable field with the Save button, the list
 * is redrawn so nothing is highlighted.
 */
function startNewNote() {
  selectedId = null;
  savedText = '';
  noteText.value = '';
  noteText.readOnly = false;
  noteDate.textContent = '';
  saveBtn.hidden = false;
  updateSaveButton();
  clearError();
  renderList();
  noteText.focus();
}

/*
 * openFirstNote
 * The default screen: the first (newest) note of the list is opened.
 * Used at startup and after a delete. Only when there are no notes at
 * all, an empty new note is shown instead.
 */
function openFirstNote() {
  if (notes.length > 0) {
    selectNote(notes[0].id);
  } else {
    startNewNote();
  }
}

/*
 * fetchPage
 * Talks to the API: GET /api/notes?limit=...&offset=... and returns
 * one page of notes. A non-2xx status becomes an error with a readable
 * message. The server does not tell how many notes there are in total,
 * so a page shorter than PAGE_SIZE means "no more notes" (hasMore).
 */
async function fetchPage(offset) {
  const response = await fetch('/api/notes?limit=' + PAGE_SIZE + '&offset=' + offset);

  if (!response.ok) {
    throw new Error(await readError(response));
  }

  const page = await response.json();
  if (page.length === PAGE_SIZE) {
    hasMore = true;
  } else {
    hasMore = false;
  }
  return page;
}

/*
 * loadNotes
 * Loads the first page and makes it the new "notes" state, then redraws
 * the list. The server is the source of truth: after a create we reload
 * the list instead of building notes locally, because id and created_at
 * are created by the database.
 */
async function loadNotes() {
  notes = await fetchPage(0);
  renderList();
}

/*
 * loadMore
 * The "Load more" button: asks for the next page (the offset is the
 * number of notes we already have) and appends it to the list.
 */
async function loadMore() {
  clearError();
  loadMoreBtn.disabled = true;

  try {
    const page = await fetchPage(notes.length);
    notes = notes.concat(page);
    renderList();
  } catch (err) {
    showError(err.message);
  } finally {
    loadMoreBtn.disabled = !hasMore;
  }
}

/*
 * saveNote
 * Talks to the API with {"text": "..."} in the body (the Content-Type
 * header tells the server that the body is JSON).
 * A new note (selectedId is null) is sent with POST /api/notes; an
 * opened note is sent with PUT /api/notes/{id}.
 * Success: after POST the list is reloaded (the new note is the first
 * one); after PUT the note is replaced in the list on the spot, so the
 * pages loaded so far stay. Then the saved note is opened again.
 * Any error status shows the "detail" field of the API.
 * The Save button is disabled while the request runs and enabled
 * again in "finally", which runs on success and on error.
 */
async function saveNote() {
  clearError();
  saveBtn.disabled = true;

  let url = '/api/notes';
  let method = 'POST';
  if (selectedId !== null) {
    url = '/api/notes/' + selectedId;
    method = 'PUT';
  }

  try {
    const response = await fetch(url, {
      method: method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: noteText.value }),
    });

    if (!response.ok) {
      showError(await readError(response));
      return;
    }

    const saved = await response.json();
    if (method === 'POST') {
      await loadNotes();
    } else {
      for (let i = 0; i < notes.length; i++) {
        if (notes[i].id === saved.id) {
          notes[i] = saved;
        }
      }
    }
    selectNote(saved.id);
  } catch (err) {
    showError('Request failed: ' + err.message);
  } finally {
    updateSaveButton();
  }
}

/*
 * askToDelete
 * The trash icon of a note in the list: opens the confirmation window (a
 * <dialog> shown with showModal(): the rest of the page is blocked and
 * dimmed, Esc closes it). Nothing is deleted yet. The window names the
 * note, so the user sees what is about to disappear.
 */
function askToDelete(id) {
  const note = notes.find((n) => n.id === id);
  if (!note) return;

  pendingDeleteId = id;
  confirmText.textContent = 'Delete "' + getTitle(note.text) + '"?';
  confirmDialog.showModal();
}

/*
 * cancelDelete
 * The Cancel button of the window: just closes it.
 */
function cancelDelete() {
  pendingDeleteId = null;
  confirmDialog.close();
}

/*
 * confirmDelete
 * The Delete button of the window: closes it and does the deletion.
 */
function confirmDelete() {
  const id = pendingDeleteId;
  pendingDeleteId = null;
  confirmDialog.close();
  if (id !== null) deleteNote(id);
}

/*
 * deleteNote
 * Talks to the API: DELETE /api/notes/{id}, after the user confirmed
 * in the window. The answer is 204 without a body, so the body is not
 * read. The note is removed from the list on the spot (the offset for
 * "Load more" is the length of the list, so it stays right). If the
 * deleted note was the opened one, the first note of the list opens;
 * otherwise the opened note stays. An error (for example 404 when the
 * note was deleted elsewhere) is shown under the field.
 */
async function deleteNote(id) {
  clearError();

  try {
    const response = await fetch('/api/notes/' + id, { method: 'DELETE' });

    if (!response.ok) {
      showError(await readError(response));
      return;
    }

    notes = notes.filter((n) => n.id !== id);
    if (id === selectedId) {
      openFirstNote();
    } else {
      renderList();
    }
  } catch (err) {
    showError('Request failed: ' + err.message);
  }
}

/*
 * updateAskButton
 * The Ask button works only when the question has some text (the API
 * rejects an empty question with 422).
 */
function updateAskButton() {
  askBtn.disabled = questionInput.value.trim() === '';
}

/*
 * escapeHtml
 * Makes a text safe to put into HTML: the characters that start a tag or an
 * attribute become harmless text.
 */
function escapeHtml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/*
 * renderInline
 * Escapes one line and turns the marks inside it into tags:
 * `code`, **bold**, *italic*. The text is escaped FIRST, so whatever the model
 * (or a note) contains can never become a tag of its own.
 */
function renderInline(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>');
}

/*
 * renderMarkdown
 * A small Markdown for the answers of the assistant: paragraphs, "-" and "1."
 * lists, headings (shown as bold text), **bold**, *italic*, `code`.
 * No links and no images on purpose: that keeps it short and safe. Everything
 * goes through escapeHtml first, so the result is safe for innerHTML.
 */
function renderMarkdown(text) {
  const html = [];
  let paragraph = [];
  let list = null; // 'ul' or 'ol' while a list is open

  const closeParagraph = () => {
    if (paragraph.length > 0) {
      html.push('<p>' + paragraph.map(renderInline).join('<br>') + '</p>');
      paragraph = [];
    }
  };
  const closeList = () => {
    if (list !== null) {
      html.push('</' + list + '>');
      list = null;
    }
  };
  const openList = (kind) => {
    if (list !== kind) {
      closeList();
      html.push('<' + kind + '>');
      list = kind;
    }
  };

  for (const line of text.split('\n')) {
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
    const heading = line.match(/^#{1,6}\s+(.*)$/);

    if (bullet) {
      closeParagraph();
      openList('ul');
      html.push('<li>' + renderInline(bullet[1]) + '</li>');
    } else if (numbered) {
      closeParagraph();
      openList('ol');
      html.push('<li>' + renderInline(numbered[1]) + '</li>');
    } else if (heading) {
      closeParagraph();
      closeList();
      html.push('<p><strong>' + renderInline(heading[1]) + '</strong></p>');
    } else if (line.trim() === '') {
      closeParagraph();
      closeList();
    } else {
      closeList();
      paragraph.push(line);
    }
  }
  closeParagraph();
  closeList();
  return html.join('');
}

/*
 * addMessage
 * Adds one bubble to the chat and scrolls down to it. kind is "user",
 * "assistant" or "error" (it becomes a CSS class). The text of the user and
 * the errors are put in with textContent (plain text); the answers of the
 * assistant go through renderMarkdown, which escapes the text first.
 * Returns the bubble, so "Thinking..." can be replaced by the answer.
 */
function addMessage(kind, text) {
  const bubble = document.createElement('div');
  bubble.className = 'message ' + kind;
  setBubbleText(bubble, text);
  chat.append(bubble);
  chat.scrollTop = chat.scrollHeight;
  return bubble;
}

/*
 * setBubbleText
 * Puts a text into a bubble: Markdown for the answers of the assistant
 * (but not for "Thinking..."), plain text for everything else.
 */
function setBubbleText(bubble, text) {
  const isAnswer = bubble.classList.contains('assistant') && !bubble.classList.contains('waiting');
  if (isAnswer) {
    bubble.innerHTML = renderMarkdown(text);
  } else {
    bubble.textContent = text;
  }
}

/*
 * addProposal
 * The assistant offers a note (the field "proposed_note" of the answer). The
 * text is shown in a card with the button "Save note". NOTHING is stored
 * until the click: the button sends the ordinary POST /api/notes with the
 * text, exactly like the Save button of the editor. The text goes in with
 * textContent (plain text), so it can never become HTML.
 */
function addProposal(text) {
  const card = document.createElement('div');
  card.className = 'message assistant proposal';

  const label = document.createElement('div');
  label.className = 'proposal-label';
  label.textContent = 'Proposed note';

  const body = document.createElement('div');
  body.className = 'proposal-text';
  body.textContent = text;

  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'proposal-button';
  button.textContent = 'Save note';
  button.addEventListener('click', () => saveProposal(text, button));

  card.append(label, body, button);
  chat.append(card);
  chat.scrollTop = chat.scrollHeight;
}

/*
 * saveProposal
 * The click on "Save note" of a proposal: creates the note, reloads the list
 * and opens the new note. The button is disabled during the request and
 * stays disabled ("Saved") after a success, so one proposal makes one note.
 * An error enables the button again, so the user can try once more.
 */
async function saveProposal(text, button) {
  button.disabled = true;
  button.textContent = 'Saving...';

  try {
    const response = await fetch('/api/notes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: text }),
    });

    if (!response.ok) {
      button.disabled = false;
      button.textContent = 'Save note';
      showError(await readError(response));
      return;
    }

    const saved = await response.json();
    await loadNotes();
    selectNote(saved.id);
    button.textContent = 'Saved';
  } catch (err) {
    button.disabled = false;
    button.textContent = 'Save note';
    showError('Request failed: ' + err.message);
  }
}

/*
 * askAssistant
 * Talks to the API: POST /api/agent/ask with {"question": "..."} (the key
 * "question" is the field of AskRequest in the backend) and shows the
 * "answer" field. The question appears at once as a bubble on the right;
 * while the model works (seconds) a "Thinking..." bubble stands in place of
 * the answer. Errors use the same {"detail": "..."} format as the notes
 * (503: assistant is off or overloaded, 504: no answer in time) and are
 * shown as a red bubble. The history lives only on this page.
 */
async function askAssistant() {
  const question = questionInput.value.trim();
  if (question === '') return;

  addMessage('user', question);
  questionInput.value = '';
  askBtn.disabled = true;
  const waiting = addMessage('assistant waiting', 'Thinking...');

  try {
    const response = await fetch('/api/agent/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: question }),
    });

    if (!response.ok) {
      waiting.className = 'message error';
      waiting.textContent = await readError(response);
      return;
    }

    const data = await response.json();
    waiting.className = 'message assistant';
    setBubbleText(waiting, data.answer);
    if (data.proposed_note) {
      addProposal(data.proposed_note);
    }
  } catch (err) {
    waiting.className = 'message error';
    waiting.textContent = 'Request failed: ' + err.message;
  } finally {
    chat.scrollTop = chat.scrollHeight;
    updateAskButton();
    questionInput.focus();
  }
}

/*
 * formatTime
 * 125 seconds become "2:05": the countdown on the demo button.
 */
function formatTime(seconds) {
  const minutes = Math.floor(seconds / 60);
  const rest = String(seconds % 60).padStart(2, '0');
  return minutes + ':' + rest;
}

/*
 * renderDemo
 * Draws the demo button from the status of the service of the demo:
 * idle - the button works; running - a countdown; cooldown - a pause before the next demo;
 * limit - the limit of demos for the day is reached.
 */
const PLAY_ICON = 'M3 1.5v9l7.5-4.5z';
const PAUSE_ICON = 'M2.5 1.5h2.5v9H2.5zM7 1.5h2.5v9H7z';
let demoState = 'idle';
let demoDeadline = 0; // the moment (ms, by the clock of the page) when the running demo or the pause ends
let demoTick = null;
let demoPolling = false;

/*
 * demoSecondsLeft
 * Seconds up to the end of the running demo or of the pause, counted from the clock of the page.
 */
function demoSecondsLeft() {
  return Math.max(0, Math.ceil((demoDeadline - Date.now()) / 1000));
}

/*
 * drawDemoButton
 * Writes the text and the icon of the button for the current state. Play: a demo can run or runs;
 * pause: wait (the pause after a demo, the limit of the day).
 */
function drawDemoButton() {
  if (demoState === 'running') {
    demoBtnText.textContent = 'Demo running ' + formatTime(demoSecondsLeft());
    demoIconPath.setAttribute('d', PLAY_ICON);
  } else if (demoState === 'cooldown') {
    demoBtnText.textContent = 'Next demo in ' + formatTime(demoSecondsLeft());
    demoIconPath.setAttribute('d', PAUSE_ICON);
  } else if (demoState === 'limit') {
    demoBtnText.textContent = 'Daily limit reached';
    demoIconPath.setAttribute('d', PAUSE_ICON);
  } else {
    demoBtnText.textContent = 'Start demo';
    demoIconPath.setAttribute('d', PLAY_ICON);
  }
}

/*
 * onDemoTick
 * Every second: redraw the countdown from the clock of the page (the service is asked only every 2 seconds, so
 * the numbers would change in steps of two). At zero ask the service at once: the state has changed.
 */
function onDemoTick() {
  drawDemoButton();
  if (demoSecondsLeft() === 0 && !demoPolling) {
    pollDemo();
  }
}

function renderDemo(status) {
  demoControls.hidden = false;

  // the address of the dashboard comes from the service: Grafana is at another address on a laptop and on the server
  if (status.dashboard_url) {
    dashboardLink.href = status.dashboard_url;
    dashboardLink.hidden = false;
  } else {
    dashboardLink.hidden = true;
  }

  demoBtn.disabled = status.state !== 'idle';

  // The service tells whole seconds. The end of the countdown is moved to its word only when the state has
  // changed or the two clocks differ by more than a second and a half; otherwise the numbers on the screen
  // would jump by a second at every answer of the service.
  const serviceDeadline = Date.now() + status.seconds_left * 1000;
  if (status.state !== demoState || Math.abs(serviceDeadline - demoDeadline) > 1500) {
    demoDeadline = serviceDeadline;
  }
  demoState = status.state;
  drawDemoButton();

  // a countdown ticks once per second while it makes sense; idle and limit have nothing to count
  const counting = status.state === 'running' || status.state === 'cooldown';
  if (counting && demoTick === null) {
    demoTick = setInterval(onDemoTick, 1000);
  } else if (!counting && demoTick !== null) {
    clearInterval(demoTick);
    demoTick = null;
  }
}

/*
 * pollDemo
 * Asks the service of the demo for its status and draws the button; then asks again: every 2 seconds while
 * a demo runs or waits (a countdown), every 10 seconds otherwise (somebody else may have started one).
 * While a demo runs, the list of notes is reloaded too, so the notes of the imitated users appear and
 * disappear on the screen. Where the service does not exist (a laptop), the controls stay hidden and
 * the polling stops.
 */
let demoTimer = null;
async function pollDemo() {
  clearTimeout(demoTimer);
  demoPolling = true;
  let status = null;
  try {
    const response = await fetch('/api/demo/status');
    if (response.ok) {
      status = await response.json();
    }
  } catch {
    status = null;
  }

  demoPolling = false;
  if (status === null) {
    demoControls.hidden = true;
    clearInterval(demoTick);
    demoTick = null;
    return;
  }

  renderDemo(status);
  if (status.state === 'running') {
    loadNotes().catch(() => {});
  }
  demoTimer = setTimeout(pollDemo, status.state === 'idle' ? 10000 : 2000);
}

/*
 * startDemo
 * The "Start demo" button: POST /api/demo/start. The service answers 202 when the demo has started; 409, 429
 * when it cannot start now (a demo runs, a pause, the limit of the day, or too many clicks); the text of the
 * answer is shown under the note field. Then the status is read again either way.
 */
async function startDemo() {
  clearError();
  demoBtn.disabled = true;

  try {
    const response = await fetch('/api/demo/start', { method: 'POST' });
    if (!response.ok) {
      showError(await readError(response));
    }
  } catch (err) {
    showError('Request failed: ' + err.message);
  } finally {
    pollDemo();
  }
}

// ---------------------------------------------------------------
// Wiring and startup.
// addEventListener("click", fn) means "call fn when clicked"
// (the function name goes without parentheses: we pass the function
// itself, we do not call it now).
// On start: load notes, then open the first note; if loading
// fails, show the error text under the field.
// ---------------------------------------------------------------
newNoteBtn.addEventListener('click', startNewNote);
saveBtn.addEventListener('click', saveNote);
confirmCancelBtn.addEventListener('click', cancelDelete);
confirmDeleteBtn.addEventListener('click', confirmDelete);
loadMoreBtn.addEventListener('click', loadMore);
demoBtn.addEventListener('click', startDemo);
noteText.addEventListener('input', updateSaveButton);
questionInput.addEventListener('input', updateAskButton);
askBtn.addEventListener('click', askAssistant);
questionInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !askBtn.disabled) askAssistant();
});

// The first message of the assistant: what it can do for now
addMessage(
  'assistant intro',
  'Hi!\n\n' +
    'I am the assistant of this app. I can tell you what it does and how it is built, ' +
    'and I can **find and read your notes**, for example: "find my notes about travelling", ' +
    '"show note 5" or "how many notes do I have?". I can also **offer a new note**: ' +
    'say "save a note: buy flowers on Friday" and press the button if you like it.\n\n' +
    'I cannot change or delete notes, and I know nothing outside this app.',
);

// A tab of the app on my own computer gets another name, so it is not mixed up with the site on the server
// (the title in index.html stays the real one: the server and CI use it)
if (location.hostname === 'localhost' || location.hostname === '127.0.0.1') {
  document.title = 'DEV - SSP';
}

pollDemo();

loadNotes()
  .then(openFirstNote)
  .catch((err) => showError(err.message));