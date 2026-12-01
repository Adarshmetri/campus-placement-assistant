const filters = document.querySelector('#filters');
const driveList = document.querySelector('#drive-list');
const resultCount = document.querySelector('#result-count');
const emptyDrives = document.querySelector('#empty-drives');
const filterError = document.querySelector('#filter-error');
const askForm = document.querySelector('#ask-form');
const question = document.querySelector('#question');
const askButton = document.querySelector('#ask-button');
const examples = [...document.querySelectorAll('[data-question]')];
const currentDrive = document.querySelector('#current-drive');
const answerMode = document.querySelector('#answer-mode');
const answerStatus = document.querySelector('#answer-status');
const sources = document.querySelector('#sources');
const dateFormat = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
});

let activeDrive = null;
let activeQuestion = null;
let activeFilters = null;
let asOf = null;

function node(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

async function readJson(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'The request could not be completed.');
  return data;
}

function selectDrive(drive, moveToQuestion = false) {
  if (activeQuestion) activeQuestion.abort();
  activeQuestion = null;
  activeDrive = drive;
  for (const button of driveList.querySelectorAll('button')) {
    button.setAttribute('aria-pressed', String(button.dataset.id === String(drive?.id)));
  }
  question.value = '';
  question.disabled = !drive;
  askButton.disabled = !drive;
  for (const button of examples) button.disabled = !drive;
  currentDrive.textContent = drive ? drive.company : 'Select a drive to get started.';
  answerStatus.textContent = '';
  sources.replaceChildren();
  if (moveToQuestion) question.focus();
}

function driveButton(drive) {
  const button = node('button', 'drive', '');
  button.type = 'button';
  button.dataset.id = drive.id;
  const deadline = dateFormat.format(new Date(`${drive.deadline}T00:00:00Z`));
  const heading = node('span', 'drive-top', '');
  heading.append(
    node('span', 'drive-company', drive.company),
    node('span', 'drive-date', `${drive.is_open ? 'Closes' : 'Closed'} ${deadline}`),
  );
  button.append(
    heading,
    node('span', 'drive-meta', `${drive.role} · ${drive.location} · Minimum CGPA ${drive.min_cgpa.toFixed(1)}`),
    node('span', 'drive-branches', drive.branches.join(' · ')),
  );
  button.addEventListener('click', () => selectDrive(drive, true));
  return button;
}

async function refreshDrives() {
  if (activeFilters) activeFilters.abort();
  const controller = new AbortController();
  activeFilters = controller;
  const parameters = new URLSearchParams(new FormData(filters));
  if (asOf) parameters.set('as_of', asOf);
  filterError.hidden = true;
  try {
    const { drives } = await readJson(`/api/drives?${parameters}`, { signal: controller.signal });
    if (activeFilters !== controller) return;
    driveList.replaceChildren(...drives.map(drive => {
      const item = document.createElement('li');
      item.append(driveButton(drive));
      return item;
    }));
    resultCount.textContent = `${drives.length} ${drives.length === 1 ? 'drive' : 'drives'}`;
    emptyDrives.hidden = drives.length !== 0;
    selectDrive(drives.find(drive => drive.id === activeDrive?.id) || drives[0] || null);
  } catch (error) {
    if (error.name === 'AbortError' || activeFilters !== controller) return;
    filterError.textContent = error.message;
    filterError.hidden = false;
  }
}

function showAnswer(result) {
  answerStatus.textContent = result.answer || result.note || '';
  for (const source of result.sources) {
    const item = node('li', 'source', '');
    item.value = source.citation;
    item.append(
      node('p', 'source-title', `[${source.citation}] ${source.title}`),
      node('p', 'source-heading', `${source.kind} · ${source.heading}`),
      node('p', 'source-body', source.body),
    );
    sources.append(item);
  }
}

filters.addEventListener('submit', event => {
  event.preventDefault();
  refreshDrives();
});

for (const example of examples) {
  example.addEventListener('click', () => {
    question.value = example.dataset.question;
    question.focus();
  });
}

askForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (!activeDrive || !question.value.trim()) return;
  const controller = new AbortController();
  if (activeQuestion) activeQuestion.abort();
  activeQuestion = controller;
  askButton.disabled = true;
  answerStatus.textContent = 'Looking up the source documents…';
  sources.replaceChildren();
  try {
    const result = await readJson('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ drive_id: activeDrive.id, question: question.value }),
      signal: controller.signal,
    });
    if (activeQuestion === controller) showAnswer(result);
  } catch (error) {
    if (error.name !== 'AbortError' && activeQuestion === controller) {
      answerStatus.textContent = error.message;
    }
  } finally {
    if (activeQuestion === controller) {
      activeQuestion = null;
      askButton.disabled = false;
    }
  }
});

async function initialize() {
  try {
    const meta = await readJson('/api/meta');
    asOf = meta.as_of;
    for (const branch of meta.branches) document.querySelector('#branch').add(new Option(branch, branch));
    answerMode.textContent = meta.generation_enabled ? 'Local model with source citations' : 'Document excerpts mode';
    await refreshDrives();
  } catch (error) {
    filterError.textContent = error.message;
    filterError.hidden = false;
  }
}

initialize();
