import React, { useState, useEffect, useRef } from 'react';
import { marked } from 'marked';
import Prism from 'prismjs';
import 'prismjs/themes/prism.css';
import './ChatPanelRAG.css';
import getApiBase from '../utils/apiBase';
import { formatApiError } from '../utils/errorUtils';

const API_BASE = getApiBase();
const CHAT_REQUEST_TIMEOUT_MS = 120000;

const LM_OPTIONS = [
  { value: 'auto', label: 'Auto (free first)' },
  { value: 'gemini', label: 'Gemini (free)' },
  { value: 'groq', label: 'Groq (free API)' },
  { value: 'grok', label: 'Grok' },
  { value: 'chatgpt', label: 'ChatGPT' },
  { value: 'ollama', label: 'Llama local (free, Ollama)' },
];

const GAME_DISPLAY_NAMES = {
  take5: 'Take 5',
  pick3: 'Pick 3',
  powerball: 'Powerball',
  megamillions: 'Mega Millions',
  pick10: 'Pick 10',
  cash4life: 'Cash4Life',
  quickdraw: 'Quick Draw',
  nylotto: 'NY Lotto',
  win4: 'Win 4',
};

// REDUCTION: heavy-use items prominent, one scroll row. The rest is
// reachable by asking — typed, tapped, or voice, same handler.
const STARTER_CHIPS = [
  'Where am i',
  'Show picks for Take 5',
  "What's hot in Take 5 lately?",
  'How picks did',
  'What can you do?',
];
const CHOICE_ROW = ['Show picks', 'How picks did', 'Where am i'];

async function fetchWithTimeout(url, options = {}, timeoutMs = CHAT_REQUEST_TIMEOUT_MS) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw new Error(`Request timed out after ${Math.round(timeoutMs / 1000)}s`);
    }
    throw error;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

function buildGreeting(selectedGame) {
  const key = String(selectedGame || '').toLowerCase();
  const label = GAME_DISPLAY_NAMES[key] || (key ? key.toUpperCase() : 'all games');
  return (
    `Hey, I'm PocketPro Concierge — this chat is the face of the app, so talk to me and I run it`
    + (key ? ` for **${label}**` : ' for every NY game')
    + `. Say 'show picks', 'train all games', 'where am i', or ask what's hot — typed or by voice, watch the timeline light up.`
  );
}

function renderMarkdown(text) {
  if (typeof text !== 'string') return '';
  return marked(text);
}

function providerLabel(value) {
  return LM_OPTIONS.find((opt) => opt.value === value)?.label || value || 'Auto';
}

function isAllGamesScope(value) {
  const token = String(value || '').trim().toLowerCase();
  const compact = token.replace(/[^a-z0-9]+/g, '');
  return !token || ['all', '*', 'all_games', '__all_games__'].includes(token) || compact === 'all' || compact === 'allgames';
}

function detectGameFromPrompt(text, selectedGame) {
  const normalized = String(text || '').toLowerCase();
  if (!normalized) return isAllGamesScope(selectedGame) ? 'all' : (selectedGame || 'all');

  const aliases = {
    take5: ['take 5', 'take5', 'take-five'],
    pick3: ['pick 3', 'pick3'],
    powerball: ['powerball'],
    megamillions: ['mega millions', 'megamillions'],
    pick10: ['pick 10', 'pick10'],
    cash4life: ['cash 4 life', 'cash4life'],
    quickdraw: ['quick draw', 'quickdraw'],
    nylotto: ['ny lotto', 'nylotto'],
    win4: ['win 4', 'win4', 'win-four'],
  };

  for (const [gameKey, patterns] of Object.entries(aliases)) {
    if (patterns.some((pattern) => normalized.includes(pattern))) {
      return gameKey;
    }
  }

  if (/(all games|every game|all lottery games)/i.test(normalized) || isAllGamesScope(selectedGame)) {
    return 'all';
  }

  return selectedGame || 'all';
}

function scopeLabel(game) {
  const key = String(game || '').toLowerCase();
  return GAME_DISPLAY_NAMES[key] || (key ? key.toUpperCase() : 'All games');
}

// RAG process display. This is a process panel, never bubble text: the
// bubble stays message-only and sources stay in the "View sources"
// list. Steps show only real request facts — the live box shows the
// step the request is actually in (retrieval runs first, synchronously,
// before generation, so "Retrieving…" is the honest live step), and the
// completed box is built from the backend rag_trace.
function RagProcessSteps({ trace, live = false }) {
  if (!trace) return null;
  const steps = [];
  if (trace.tool) {
    steps.push({ state: live ? 'active' : 'done', text: 'Did that for you in the app' });
  } else if (!trace.ragEnabled) {
    steps.push({ state: live ? 'active' : 'done', text: 'Saved results OFF — answering from general know-how' });
  } else if (live) {
    steps.push({ state: 'done', text: 'Question received' });
    steps.push({ state: 'active', text: `Looking through saved past results (${trace.scope || 'All games'})` });
    steps.push({ state: 'pending', text: 'Writing your answer' });
  } else if (trace.retrieval === 'failed') {
    steps.push({ state: 'failed', text: 'Could not check saved results — treat this answer with care' });
  } else if (trace.retrieval === 'skipped') {
    steps.push({ state: 'done', text: 'Answered without checking saved results' });
  } else if (trace.sources_count > 0) {
    steps.push({ state: 'done', text: `Found ${trace.sources_count} matching past result${trace.sources_count === 1 ? '' : 's'} in ${trace.scope || 'All games'}` });
  } else {
    steps.push({ state: 'warn', text: `No chunks returned for ${trace.scope || 'All games'} — answer is not Chroma-grounded` });
  }
  if (!live && !trace.tool && trace.provider) {
    steps.push({
      state: trace.fallback ? 'warn' : 'done',
      text: trace.fallback
        ? 'Language models unavailable — answered from retrieved text'
        : `Answered by ${providerLabel(trace.provider)}`,
    });
  }
  const mark = (state) => (state === 'done' ? '✓' : state === 'failed' ? '✕' : state === 'warn' ? '!' : state === 'active' ? '…' : '○');
  return (
    <div className="rag-process" aria-label="How the answer was found">
      <div className="rag-process-title">{live ? 'Finding your answer…' : 'How the answer was found'}</div>
      <ul className="rag-process-steps">
        {steps.map((step, i) => (
          <li key={i} className={`rag-process-step ${step.state}`}>
            <span className="rag-process-mark">{mark(step.state)}</span>
            <span>{step.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// Timeline that lights up as the concierge works: heard -> understood
// -> worked -> inferred -> next. Steps come from the backend's real
// facts; while waiting, the live timeline lights the first steps.
function ConciergeTimeline({ steps }) {
  if (!steps?.length) return null;
  return (
    <ol className="concierge-timeline" aria-label="Concierge timeline">
      {steps.map((step, i) => (
        <li key={step.id || i} className={`concierge-timeline-step ${step.state || 'done'}`}
            style={{ animationDelay: `${i * 160}ms` }}>
          <span className="concierge-timeline-dot" aria-hidden="true" />
          <span>{step.label}</span>
        </li>
      ))}
    </ol>
  );
}

// Thread over time (Deo 2027-01-01): events/messages are appended
// with their timestamp; labels already shown never change and an
// identical repeat is not re-appended. Pure: input array untouched.
export function appendThreadEvent(events, event) {
  const list = events || [];
  if (!event) return list;
  const last = list[list.length - 1];
  if (last && last.label === event.label) return list;
  return [...list, event];
}

// System-action card rendered in the thread when the action fires.
// Status arrives as timestamped thread events appended in order; the
// thread scrolls with the chat. Old event labels never change.
export function ConciergeActionCard({ action, threadEvents }) {
  if (!action || action.type !== 'system_action') return null;
  const events = threadEvents?.length
    ? threadEvents
    : (action.thread_event ? [action.thread_event] : []);
  return (
    <div className="concierge-action-card" aria-label={action.label}>
      <strong>{action.card?.title || action.label}</strong>
      <span> {action.game && action.game !== 'all' ? action.game : 'all games'}</span>
      <ol className="concierge-thread" aria-label="Action thread">
        {events.map((event, i) => (
          <li key={`${event.at || i}-${i}`} className={`concierge-thread-event ${event.state || 'done'}`}>
            <time>{event.at ? new Date(event.at * 1000).toLocaleTimeString() : ''}</time>
            <span>{event.label}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function ConciergeInference({ inference }) {
  if (!inference?.inference) return null;
  const u = inference.uncertainty;
  return (
    <div className="concierge-inference" aria-label="Concierge inference">
      <strong>Concierge inference:</strong> {inference.inference}
      {u && (
        <div aria-label="Measured uncertainty">
          <strong>Measured uncertainty:</strong> {u.verdict}{' '}
          Graded picks: {u.sample_size}; hits per pick {u.mean_hits ?? '—'} vs
          chance {u.expected_mean_hits_by_chance ?? '—'}. {u.disclaimer}
        </div>
      )}
    </div>
  );
}

const LIVE_TIMELINE = [
  { id: 'heard', label: 'Heard you', state: 'done' },
  { id: 'understood', label: 'Understanding…', state: 'active' },
  { id: 'worked', label: 'Working in the app…', state: 'pending' },
  { id: 'inferred', label: 'Inferring the next move…', state: 'pending' },
];

const ChatPanelRAG = ({ game = null, isExpanded = false, onActivityChange = null, prefill = null, onAction = null }) => {
  const [messages, setMessages] = useState(() => ([
    { sender: 'bot', text: buildGreeting(game), sources: [], at: Date.now() },
  ]));
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [pendingTrace, setPendingTrace] = useState(null);
  const [useRag, setUseRag] = useState(true);
  const [lmProvider, setLmProvider] = useState(() => {
    try {
      return localStorage.getItem('pocketpro.chat.lmProvider') || 'auto';
    } catch {
      return 'auto';
    }
  });
  const [voiceNote, setVoiceNote] = useState('');
  const [voiceOut, setVoiceOut] = useState(() => {
    try { return localStorage.getItem('pocketpro.chat.voiceOut') !== 'off'; }
    catch { return true; }
  });
  const [listening, setListening] = useState(false);
  const messagesEndRef = useRef(null);
  const greetedGameRef = useRef(game);
  const prefillRef = useRef(null);

  // Ingest → chat link from the Dashboard: a prefill object fills the
  // composer (it never auto-sends) so the user can ask about the
  // latest ingest without leaving the Dashboard.
  useEffect(() => {
    if (!prefill || prefill.at === prefillRef.current || isLoading) return;
    prefillRef.current = prefill.at;
    setInput(prefill.text || '');
  }, [prefill, isLoading]);

  useEffect(() => {
    Prism.highlightAll();
  }, [messages]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    if (onActivityChange) onActivityChange(isLoading);
  }, [isLoading, onActivityChange]);

  // Scrolling thread over time: while a system action runs, poll its
  // status endpoint and APPEND each new event. Labels already shown
  // never change; identical repeats are not re-appended.
  useEffect(() => {
    const idx = messages.length - 1;
    const action = messages[idx]?.action;
    if (!action || action.type !== 'system_action' || !action.running) return undefined;
    let stopped = false;
    const timer = setInterval(async () => {
      try {
        const qs = action.game ? `?game=${encodeURIComponent(action.game)}` : '';
        const res = await fetchWithTimeout(
          `${API_BASE}${action.status_endpoint}${qs}`, {}, 10000);
        const data = await res.json().catch(() => ({}));
        if (stopped || !data.thread_event) return;
        setMessages((prev) => prev.map((msg, i) => {
          if (i !== idx) return msg;
          const next = appendThreadEvent(msg.threadEvents, data.thread_event);
          return { ...msg, threadEvents: next,
                   action: { ...msg.action, running: Boolean(data.running) } };
        }));
        if (!data.running) clearInterval(timer);
      } catch { /* next poll retries; thread keeps what it has */ }
    }, 3000);
    return () => { stopped = true; clearInterval(timer); };
  }, [messages]);

  useEffect(() => {
    try {
      localStorage.setItem('pocketpro.chat.lmProvider', lmProvider);
    } catch {
      /* ignore */
    }
  }, [lmProvider]);

  // Refresh greeting only when game changes and chat is still on the initial bot message.
  useEffect(() => {
    if (greetedGameRef.current === game) return;
    greetedGameRef.current = game;
    setMessages((prev) => {
      if (prev.length === 1 && prev[0]?.sender === 'bot') {
        return [{ sender: 'bot', text: buildGreeting(game), sources: [], at: Date.now() }];
      }
      return prev;
    });
  }, [game]);

  // Concierge speaks replies (REDUCTION, like Root's avatar voice):
  // toggle persisted, muting cancels mid-sentence, text capped.
  const speakReply = (text) => {
    if (!voiceOut || typeof window === 'undefined' || !window.speechSynthesis) return;
    const plain = String(text || '').replace(/[*_`#>]/g, '').trim().slice(0, 400);
    if (!plain) return;
    window.speechSynthesis.cancel();
    const utterance = new window.SpeechSynthesisUtterance(plain);
    utterance.lang = 'en-US';
    window.speechSynthesis.speak(utterance);
  };
  const toggleVoiceOut = () => {
    setVoiceOut((prev) => {
      const next = !prev;
      try { localStorage.setItem('pocketpro.chat.voiceOut', next ? 'on' : 'off'); } catch { /* ignore */ }
      if (!next && window.speechSynthesis) window.speechSynthesis.cancel();
      return next;
    });
  };

  const sendMessage = async (rawText) => {
    const text = String(rawText || '').trim();
    if (!text || isLoading) return;

    const isQuestion = /\?/.test(text) || /^(how|what|why|when|where|can|could|should|do i|please explain)\b/i.test(text);
    const trainIntent = !isQuestion && /\b(retrain|start training|train)\b/i.test(text);
    const tuningIntent = /(optimi[sz]e|tune|tuning|retune|re-tune|suggestion)/i.test(text);
    const toolGame = detectGameFromPrompt(text, game);

    setMessages((prev) => [...prev, { sender: 'user', text, at: Date.now() }]);
    setInput('');
    setPendingTrace(
      (trainIntent && !tuningIntent) || tuningIntent
        ? { tool: true, ragEnabled: useRag, scope: scopeLabel(toolGame) }
        : { tool: false, ragEnabled: useRag, scope: scopeLabel(game) },
    );
    setIsLoading(true);

    try {
      let payload;
      if (trainIntent && !tuningIntent) {
        payload = {
          text,
          tool: {
            name: 'train_models',
            params: { game: toolGame === 'all' ? 'all' : toolGame },
          },
        };
      } else if (tuningIntent) {
        payload = {
          text,
          tool: {
            name: 'optimize_suggestions',
            params: { game: toolGame === 'all' ? 'all' : toolGame },
          },
        };
      } else {
        payload = {
          text,
          game: isAllGamesScope(game) ? null : game,
          use_rag: useRag,
          lm_provider: lmProvider || 'auto',
        };
      }

      const response = await fetchWithTimeout(`${API_BASE}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(formatApiError({ response: { data } }, `Request failed (${response.status})`));
      }

      speakReply(data.response || "Sorry, I didn't get a response.");
      setMessages((prev) => [
        ...prev,
        {
          sender: 'bot',
          at: Date.now(),
          text: data.response || "Sorry, I didn't get a response.",
          sources: data.sources || [],
          contextUsed: Boolean(data.context_used),
          sourcesCount: data.sources_count || 0,
          lmProvider: data.lm_provider || lmProvider,
          inference: data.inference || null,
          timeline: data.timeline || [],
          action: data.action || null,
          threadEvents: data.action?.thread_event ? [data.action.thread_event] : [],
          ragTrace: data.rag_trace ? {
            tool: Boolean(data.tool_name),
            ragEnabled: data.rag_trace.rag_enabled,
            retrieval: data.rag_trace.retrieval,
            reason: data.rag_trace.reason || null,
            scope: data.rag_trace.scope,
            sources_count: data.rag_trace.sources_count || 0,
            provider: data.rag_trace.provider || null,
            fallback: Boolean(data.rag_trace.fallback),
          } : null,
        },
      ]);
      if (data.action && onAction) onAction(data.action);
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        {
          sender: 'bot',
          at: Date.now(),
          text: `I'm here — that didn't reach me cleanly (${error?.message || 'chat service unreachable'}). Nothing ran and nothing was faked; try again, or tap a starter below.`,
          sources: [],
          inference: { always_infers: true, inference: 'I infer the connection, not your ask, is the blocker; next move is retry once the backend answers.' },
          timeline: [
            { id: 'heard', label: 'Heard you', state: 'done' },
            { id: 'worked', label: 'Could not reach the app', state: 'warn' },
            { id: 'next', label: 'Next step: try again', state: 'active' },
          ],
          ragTrace: {
            ragEnabled: useRag,
            retrieval: 'failed',
            scope: scopeLabel(game),
            sources_count: 0,
            provider: null,
            fallback: false,
          },
        },
      ]);
    } finally {
      setPendingTrace(null);
      setIsLoading(false);
    }
  };

  // Voice runs the exact same sendMessage handler as typing/taps.
  const startVoice = () => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
      setVoiceNote('Voice is not supported in this browser — type it plain and I will run it the same way.');
      return;
    }
    const recognition = new Recognition();
    recognition.lang = 'en-US';
    recognition.interimResults = true;
    setListening(true);
    setVoiceNote('Listening… say it plain, like "show picks for Take 5".');
    let voiceSent = false;
    recognition.onresult = (event) => {
      // Interim partials display only; the final transcript sends once.
      let interim = '';
      let final = '';
      for (const result of event.results || []) {
        if (result.isFinal) final += result[0]?.transcript || '';
        else interim += result[0]?.transcript || '';
      }
      if (interim) setInput(interim);
      if (final && !voiceSent) {
        voiceSent = true;
        setListening(false);
        setVoiceNote('');
        sendMessage(final);
      }
    };
    recognition.onerror = () => {
      setListening(false);
      setVoiceNote('I did not catch that — tap the mic and try again, or type it.');
    };
    recognition.onend = () => setListening(false);
    recognition.start();
  };

  const clearChat = () => {
    if (isLoading) return;
    setMessages([{ sender: 'bot', text: buildGreeting(game), sources: [], at: Date.now() }]);
  };

  const panelClassName = `chat-panel-rag ${isExpanded || isLoading ? 'is-expanded' : 'is-compact'}`;

  return (
    <div className={panelClassName}>
      <div className="chat-header-rag">
        <div className="chat-header-left">
          <h3>Ask PocketPro</h3>
          {game && <span className="chat-game-badge">{String(game).toUpperCase()}</span>}
        </div>
        <div className="chat-header-right">
          <button
            type="button"
            className="chat-clear-btn"
            onClick={toggleVoiceOut}
            aria-pressed={voiceOut}
            aria-label={`Concierge voice ${voiceOut ? 'on' : 'off'} — tap to turn ${voiceOut ? 'off' : 'on'}`}
          >
            🔊 Voice {voiceOut ? 'on' : 'off'}
          </button>
          <details className="chat-options">
            <summary>Options</summary>
            <div className="chat-options-body">
              <label className="chat-select-label" htmlFor="chat-lm-provider">
                Helper
                <select
                  id="chat-lm-provider"
                  className="chat-select"
                  value={lmProvider}
                  onChange={(e) => setLmProvider(e.target.value)}
                  disabled={isLoading}
                >
                  {LM_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </label>
              <label className="rag-toggle">
                <input
                  type="checkbox"
                  checked={useRag}
                  onChange={() => setUseRag((v) => !v)}
                  disabled={isLoading}
                />
                <span className={`toggle-label ${useRag ? 'active' : ''}`}>
                  Saved results {useRag ? 'ON' : 'OFF'}
                </span>
              </label>
            </div>
          </details>
          <button
            type="button"
            className="chat-clear-btn"
            onClick={clearChat}
            disabled={isLoading}
            title="Clear conversation"
          >
            Clear
          </button>
        </div>
      </div>

      <div className="chat-window-rag">
        {messages.map((msg, index) => (
          <div key={`${msg.at || 'msg'}-${index}`} className={`chat-message-rag ${msg.sender}`}>
            <div className="message-container">
              <div className="message-bubble">
                {msg.sender === 'user' ? (
                  msg.text
                ) : (
                  <div dangerouslySetInnerHTML={{ __html: renderMarkdown(msg.text) }} />
                )}
              </div>
              {msg.at && (
                <time
                  className="message-time"
                  dateTime={new Date(msg.at).toISOString()}
                >
                  {new Date(msg.at).toLocaleTimeString()}
                </time>
              )}
              {msg.sender === 'bot' && (
                <div className="message-meta">
                  {msg.lmProvider && (
                    <span className="meta-chip">{providerLabel(msg.lmProvider)}</span>
                  )}
                  {msg.contextUsed && msg.sources?.length > 0 && (
                    <span className="sources-badge">
                      {msg.sources.length} source{msg.sources.length === 1 ? '' : 's'}
                    </span>
                  )}
                </div>
              )}
            </div>

            {msg.sources?.length > 0 && (
              <details className="message-sources">
                <summary>View sources</summary>
                {msg.sources.map((source, i) => (
                  <div key={i} className="source-item">
                    {source.game && <span className="source-game">{source.game}</span>}
                    <span className="source-content">{source.content}</span>
                    {typeof source.distance === 'number' && (
                      <span className="source-distance">
                        Score: {(1 - source.distance).toFixed(3)}
                      </span>
                    )}
                  </div>
                ))}
              </details>
            )}

            {msg.sender === 'bot' && (
              <ConciergeActionCard action={msg.action} threadEvents={msg.threadEvents} />
            )}
            {msg.sender === 'bot' && <ConciergeTimeline steps={msg.timeline} />}
            {msg.sender === 'bot' && <ConciergeInference inference={msg.inference} />}
            {msg.sender === 'bot' && msg.ragTrace && (
              <RagProcessSteps trace={msg.ragTrace} />
            )}
            {msg.sender === 'bot' && index === messages.length - 1 && !isLoading && messages.length > 1 && (
              <div className="chat-choices" aria-label="Next choices">
                {CHOICE_ROW.map((choice) => (
                  <button
                    key={choice}
                    type="button"
                    className="chat-chip chat-choice"
                    onClick={() => sendMessage(choice)}
                  >
                    ▶ {choice}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}

        {isLoading && <ConciergeTimeline steps={LIVE_TIMELINE} />}
        {isLoading && pendingTrace && (
          <RagProcessSteps trace={pendingTrace} live />
        )}

        {isLoading && (
          <div className="chat-message-rag bot">
            <div className="message-bubble loading">
              <span className="spinner-dot" />
              <span className="spinner-dot" />
              <span className="spinner-dot" />
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
        className="chat-input-form-rag"
      >
        {!isLoading && (
          <div className="chat-chips" aria-label="Quick choices">
            {STARTER_CHIPS.map((chip) => (
              <button
                key={chip}
                type="button"
                className="chat-chip"
                onClick={() => sendMessage(chip)}
              >
                {chip}
              </button>
            ))}
          </div>
        )}
        <div className="input-wrapper">
          <textarea
            value={input}
            rows={1}
            onChange={(e) => {
              setInput(e.target.value);
              e.target.style.height = 'auto';
              e.target.style.height = `${Math.min(e.target.scrollHeight, 120)}px`;
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendMessage(input);
              }
            }}
            placeholder="Talk to PocketPro…"
            autoFocus
            disabled={isLoading}
            className="chat-input-rag"
            aria-label="Chat message input"
          />
          <button
            type="button"
            className="chat-voice-btn"
            onClick={startVoice}
            disabled={isLoading || listening}
            aria-label="Talk to PocketPro by voice"
          >
            {listening ? 'Listening…' : '🎤 Talk'}
          </button>
          <button
            type="submit"
            disabled={isLoading || !input.trim()}
            className="chat-send-btn"
          >
            {isLoading ? '…' : 'Send'}
          </button>
        </div>
        {voiceNote && <p className="chat-voice-note" role="status">{voiceNote}</p>}
      </form>
    </div>
  );
};

export default ChatPanelRAG;
