'use strict';

const sample = [
  '081109 203615 148 INFO dfs.DataNode$DataXceiver: Receiving block blk_-1608999687919862906 src: /10.0.0.1:50010 dest: /10.0.0.2:50010',
  '081109 203616 145 INFO dfs.DataNode$PacketResponder: Received block blk_-1608999687919862906 of size 67108864 from /10.0.0.1',
  '081109 203616 145 INFO dfs.DataNode$PacketResponder: PacketResponder 0 for block blk_-1608999687919862906 terminating'
].join('\n');

const byId = (id) => document.getElementById(id);
const form = byId('analysis-form');
const editor = byId('logs');
const submit = byId('submit');
const example = byId('example');
const clear = byId('clear');
const verdict = byId('verdict');
const modelResults = byId('model-results');
const filter = byId('filter');
const previous = byId('previous');
const next = byId('next');
const retry = byId('retry');
const score = new Intl.NumberFormat('ru-RU', { maximumSignificantDigits: 6 });
const date = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'short', timeStyle: 'medium' });
const limit = 10;
let offset = 0;
let historyRequest;
let running = false;
let healthRequest = 0;

const readLogs = () => editor.value.split(/\r\n|\n|\r/).filter((line) => line.trim());
const decisionText = (value) => value === null ? 'Нет решения' : value ? 'Аномалия' : 'Норма';
const decisionTone = (value) => value === null ? 'neutral' : value ? 'anomaly' : 'normal';

function controls() {
  const count = readLogs().length;
  byId('line-count').textContent = `Строк: ${count}`;
  submit.disabled = running || count === 0;
  example.disabled = running || editor.value === sample;
  clear.disabled = running || editor.value === '';
  editor.readOnly = running;
  submit.textContent = running ? 'Проверяем…' : 'Проверить сессию';
}

function showVerdict(tone, title, detail) {
  verdict.dataset.tone = tone;
  byId('verdict-title').textContent = title;
  byId('verdict-detail').textContent = detail;
}

function onEdit() {
  if (!modelResults.hidden || verdict.dataset.tone !== 'neutral' || byId('verdict-title').textContent === 'Нет решения') {
    modelResults.hidden = true;
    showVerdict('neutral', 'Анализ еще не запущен', 'Запустите проверку, чтобы получить результат для новых строк.');
  }
  controls();
}

function replaceInput(value) {
  editor.value = value;
  onEdit();
  editor.focus();
}

function row(values) {
  const element = document.createElement('tr');
  for (const value of values) element.insertCell().textContent = value;
  return element;
}

function renderResult(data) {
  const result = data.is_anomaly;
  if (!(result === null || typeof result === 'boolean') || !Array.isArray(data.model_results)) {
    throw new Error('Неожиданный формат ответа.');
  }
  const rows = data.model_results.map((item) => {
    const element = row([
      item.model,
      decisionText(item.is_anomaly),
      item.score == null ? 'Нет оценки' : score.format(item.score)
    ]);
    element.cells[1].dataset.tone = decisionTone(item.is_anomaly);
    return element;
  });
  byId('models').replaceChildren(...rows);
  modelResults.hidden = rows.length === 0;
  const detail = result === null ? 'Ни одна модель не дала решения.' : 'Итог по ответам подключенных моделей.';
  showVerdict(decisionTone(result), decisionText(result), detail);
}

async function checkConnection() {
  const request = ++healthRequest;
  let ready = false;
  try {
    const response = await fetch('/health', { signal: AbortSignal.timeout(5000), cache: 'no-store' });
    ready = response.ok && (await response.json()).status === 'ok';
  } catch {
    ready = false;
  }
  if (request !== healthRequest) return;
  const label = byId('connection');
  label.dataset.state = ready ? 'ready' : 'offline';
  label.textContent = ready ? 'Сервис готов' : 'API недоступен';
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const logs = readLogs();
  if (running || !logs.length) return;
  running = true;
  controls();
  modelResults.hidden = true;
  showVerdict('neutral', 'Идет анализ', 'Ждем ответа от сервиса.');
  try {
    const response = await fetch('/forward', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ logs }),
      signal: AbortSignal.timeout(30000)
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const validation = response.status === 422 || response.status === 400;
      const detail = validation && typeof data?.detail === 'string'
        ? data.detail
        : validation ? 'Проверьте формат и убедитесь, что строки относятся к одному блоку.' : `API вернул код ${response.status}. Повторите запрос.`;
      showVerdict('error', validation ? 'Сервис не принял логи' : 'Не удалось выполнить анализ', detail);
    } else if (data) {
      try {
        renderResult(data);
        if (location.hash === '#history') await loadHistory(0);
      } catch {
        showVerdict('error', 'Не удалось прочитать ответ', 'Ответ API не соответствует ожидаемому формату.');
      }
    } else {
      showVerdict('error', 'Не удалось прочитать ответ', 'API вернул пустой или некорректный ответ.');
    }
  } catch (error) {
    const title = error.name === 'TimeoutError' ? 'Сервис долго не отвечает' : 'Не удалось подключиться';
    showVerdict('error', title, 'Введенные строки остались в поле. Попробуйте еще раз.');
  } finally {
    running = false;
    controls();
    void checkConnection();
  }
});

async function loadHistory(pageOffset) {
  historyRequest?.abort();
  const request = new AbortController();
  historyRequest = request;
  const status = byId('history-status');
  const content = byId('history-content');
  const pager = byId('pager');
  status.textContent = 'Загружаем историю…';
  content.hidden = true;
  pager.hidden = true;
  retry.hidden = true;
  const params = new URLSearchParams({ limit: String(limit), offset: String(pageOffset) });
  if (filter.value) params.set('is_anomaly', filter.value);
  try {
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(10000)]);
    const response = await fetch(`/history?${params}`, { signal, cache: 'no-store' });
    if (!response.ok) throw new Error(String(response.status));
    const data = await response.json();
    if (historyRequest !== request || request.signal.aborted) return;
    const rows = data.items.map((item) => {
      const element = row([
        date.format(new Date(item.requested_at)),
        decisionText(item.is_anomaly),
        `${score.format(item.duration_ms)} мс`
      ]);
      element.cells[1].dataset.tone = decisionTone(item.is_anomaly);
      return element;
    });
    byId('history-rows').replaceChildren(...rows);
    offset = pageOffset;
    previous.disabled = offset === 0;
    next.disabled = !data.has_more;
    byId('page-number').textContent = `Страница ${offset / limit + 1}`;
    content.hidden = rows.length === 0;
    pager.hidden = previous.disabled && next.disabled;
    status.textContent = rows.length ? '' : 'Проверок с таким решением пока нет.';
  } catch {
    if (historyRequest !== request || request.signal.aborted) return;
    status.textContent = 'Не удалось загрузить историю.';
    retry.hidden = false;
  }
}

function setView(focusHeading = false) {
  const history = location.hash === '#history';
  byId('check-view').hidden = history;
  byId('history-view').hidden = !history;
  byId(history ? 'nav-history' : 'nav-check').setAttribute('aria-current', 'page');
  byId(history ? 'nav-check' : 'nav-history').removeAttribute('aria-current');
  if (focusHeading) byId(history ? 'history-title' : 'check-title').focus();
  if (history) void loadHistory(0);
  else historyRequest?.abort();
}

editor.addEventListener('input', onEdit);
editor.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});
example.addEventListener('click', () => {
  if (!editor.value.trim() || window.confirm('Заменить введенные логи примером?')) replaceInput(sample);
});
clear.addEventListener('click', () => replaceInput(''));
filter.addEventListener('change', () => void loadHistory(0));
previous.addEventListener('click', () => void loadHistory(Math.max(0, offset - limit)));
next.addEventListener('click', () => void loadHistory(offset + limit));
retry.addEventListener('click', () => void loadHistory(0));
window.addEventListener('hashchange', () => setView(true));
if (navigator.platform.startsWith('Mac')) byId('modifier').textContent = '⌘';
controls();
setView();
void checkConnection();
