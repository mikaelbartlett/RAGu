const API_URL = window.appConfig?.apiUrl ?? 'http://localhost:8000/chat';

const form = document.getElementById('chat-form');
const input = document.getElementById('question');
const log = document.getElementById('chat-log');
window.chatUtils = {
  scrollToBottom: (...args) => scrollToBottom(...args),
};

if (form && input && log) {
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question) {
      return;
    }

    removeEmptyState();
    addMessage('user', question);
    const assistantMessage = addMessage('assistant', '…thinking');
    scrollToBottom();

    input.value = '';
    input.focus();
    setLoading(true);

    try {
      const result = await sendQuestion(question);
      const messageBody = assistantMessage.querySelector('.message');
      if (messageBody) {
        if (result.answer_html) {
          messageBody.innerHTML = result.answer_html;
        } else {
          messageBody.textContent = result.answer ?? '';
        }
      }
      const sourcesDetails = assistantMessage.querySelector('.sources');
      if (sourcesDetails) {
        const list = sourcesDetails.querySelector('ul');
        if (Array.isArray(result.sources) && result.sources.length && list) {
          list.innerHTML = '';
          for (const source of result.sources) {
            const item = document.createElement('li');
            item.textContent = source;
            list.appendChild(item);
          }
          sourcesDetails.hidden = false;
        } else {
          sourcesDetails.hidden = true;
        }
      }
    } catch (error) {
      console.error('Chat request failed', error);
      const errorBody = assistantMessage.querySelector('.message');
      if (errorBody) {
        errorBody.textContent = 'Sorry, something went wrong.';
      }
    } finally {
      setLoading(false);
      scrollToBottom();
    }
  });
}

function removeEmptyState() {
  const emptyState = log.querySelector('.empty-state');
  if (emptyState) {
    emptyState.remove();
  }
}

function addMessage(role, text, { html = false } = {}) {
  const template = log.querySelector(`article.${role}`);
  const message = template.cloneNode(true);
  message.hidden = false;
  const content = message.querySelector('.message');
  if (content) {
    if (html) {
      content.innerHTML = text;
    } else {
      content.textContent = text;
    }
  }
  const sourcesDetails = message.querySelector('.sources');
  if (sourcesDetails) {
    sourcesDetails.hidden = true;
    const list = sourcesDetails.querySelector('ul');
    if (list) {
      list.innerHTML = '';
    }
  }
  log.appendChild(message);
  requestAnimationFrame(() => scrollToBottom());
  return message;
}

async function sendQuestion(question) {
  const response = await fetch(API_URL, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ question }),
  });

  if (!response.ok) {
    throw new Error(`Server error: ${response.status}`);
  }

  return response.json();
}

function scrollToBottom({ smooth = true } = {}) {
  if (!log) return;
  const behavior = smooth ? 'smooth' : 'auto';
  log.scrollTo({ top: log.scrollHeight, behavior });
}

function setLoading(isLoading) {
  const submitButton = document.getElementById('send-button');
  if (!submitButton) return;
  if (isLoading) {
    submitButton.setAttribute('aria-busy', 'true');
    submitButton.setAttribute('aria-label', 'Sending question');
    submitButton.value = 'Asking…';
    submitButton.disabled = true;
  } else {
    submitButton.removeAttribute('aria-busy');
    submitButton.setAttribute('aria-label', 'Ask a question');
    submitButton.value = 'Ask';
    submitButton.disabled = false;
  }
}

export {};

