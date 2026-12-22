import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import ChatPanelRAG from './ChatPanelRAG';

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let container;
let root;
beforeEach(() => {
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
  global.fetch = jest.fn(async () => ({
    ok: true,
    json: async () => ({
      response: 'Done — Number picks is open and lit up below.',
      sources: [],
      lm_provider: 'concierge',
      intent: 'open:predict',
      action: { type: 'open_section', section: 'predict' },
      inference: { always_infers: true, inference: 'I infer picks is what you want in front of you.' },
      timeline: [
        { id: 'heard', label: 'Heard you', state: 'done' },
        { id: 'understood', label: 'Understood: open predict', state: 'done' },
        { id: 'worked', label: 'Opened Number picks', state: 'done' },
        { id: 'inferred', label: 'Inferred the next move', state: 'done' },
        { id: 'next', label: 'Next step is yours', state: 'active' },
      ],
      rag_trace: null,
    }),
  }));
});
afterEach(() => {
  act(() => root.unmount());
  container.remove();
});

const flush = async () => { await act(async () => {}); };

test('chat is the face: verbal greeting, voice, timeline lights, inference, action handoff', async () => {
  const onAction = jest.fn();
  act(() => { root.render(<ChatPanelRAG game="take5" isExpanded onAction={onAction} />); });
  expect(container.textContent).toMatch(/this chat is the face of the app/i);
  expect(container.querySelector('[aria-label="Talk to PocketPro by voice"]')).toBeTruthy();

  const input = container.querySelector('[aria-label="Chat message input"]');
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  act(() => {
    setter.call(input, 'show picks for Take 5');
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  const send = [...container.querySelectorAll('button')].find((b) => b.textContent === 'Send');
  await act(async () => { send.click(); });
  await flush();

  expect(container.textContent).toMatch(/Number picks is open/i);
  expect(container.querySelector('[aria-label="Concierge timeline"]')).toBeTruthy();
  expect(container.textContent).toMatch(/Heard you/);
  expect(container.textContent).toMatch(/Concierge inference:/);
  expect(onAction).toHaveBeenCalledWith({ type: 'open_section', section: 'predict' });
});

test('voice unsupported is honest, typed handler offered', () => {
  delete window.SpeechRecognition;
  delete window.webkitSpeechRecognition;
  act(() => { root.render(<ChatPanelRAG isExpanded />); });
  const mic = container.querySelector('[aria-label="Talk to PocketPro by voice"]');
  act(() => { mic.click(); });
  expect(container.textContent).toMatch(/Voice is not supported in this browser/i);
});
