import { useState } from 'react';
import { api } from '../lib/api';

interface ChatMessage {
  role: 'user' | 'assistant';
  text: string;
  toolCalls?: string[];
  isError?: boolean;
}

export function AIChatDrawer({ sessionId, open, onToggle }: { sessionId: string | null; open: boolean; onToggle: () => void }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);

  async function send() {
    if (!sessionId || !input.trim()) return;
    const question = input.trim();
    setMessages((m) => [...m, { role: 'user', text: question }]);
    setInput('');
    setLoading(true);
    try {
      const res = await api.ask(sessionId, question);
      setMessages((m) => [
        ...m,
        { role: 'assistant', text: res.answer, toolCalls: res.tool_calls_made.map((t) => t.tool) },
      ]);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      const friendly = msg.includes('503')
        ? "The AI Engineer needs ANTHROPIC_API_KEY set on the server — the tool layer and loop are tested, but no live key is configured here."
        : msg;
      setMessages((m) => [...m, { role: 'assistant', text: friendly, isError: true }]);
    } finally {
      setLoading(false);
    }
  }

  if (!open) {
    return (
      <button
        onClick={onToggle}
        style={{
          position: 'fixed',
          right: 16,
          top: 16,
          background: 'var(--bg-panel-raised)',
          border: '1px solid var(--line-hairline)',
          color: 'var(--text-primary)',
          borderRadius: 'var(--radius-sm)',
          padding: '8px 12px',
          fontSize: 12,
        }}
      >
        AI Engineer
      </button>
    );
  }

  return (
    <div
      style={{
        width: 300,
        flexShrink: 0,
        borderLeft: '1px solid var(--line-hairline)',
        display: 'flex',
        flexDirection: 'column',
        height: '100%',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: 12, borderBottom: '1px solid var(--line-hairline)' }}>
        <span style={{ fontSize: 13, fontWeight: 600 }}>AI Engineer</span>
        <button onClick={onToggle} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', fontSize: 13 }}>
          ✕
        </button>
      </div>

      <div style={{ flex: 1, overflowY: 'auto', padding: 12 }}>
        {messages.length === 0 && (
          <div style={{ fontSize: 12, color: 'var(--text-faint)' }}>
            Ask about balance, tyre trends, brake fade, or what to focus on for this stint.
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} style={{ marginBottom: 12 }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 2 }}>{m.role === 'user' ? 'You' : 'Engineer'}</div>
            <div style={{ fontSize: 13, color: m.isError ? 'var(--text-faint)' : 'var(--text-primary)', whiteSpace: 'pre-wrap' }}>
              {m.text}
            </div>
            {m.toolCalls && m.toolCalls.length > 0 && (
              <div className="mono" style={{ fontSize: 10, color: 'var(--text-faint)', marginTop: 4 }}>
                tools: {m.toolCalls.join(', ')}
              </div>
            )}
          </div>
        ))}
        {loading && <div style={{ fontSize: 12, color: 'var(--text-faint)' }}>Thinking…</div>}
      </div>

      <div style={{ padding: 12, borderTop: '1px solid var(--line-hairline)', display: 'flex', gap: 6 }}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && void send()}
          placeholder="Ask a question…"
          disabled={!sessionId}
          style={{
            flex: 1,
            background: 'var(--bg-panel-raised)',
            border: '1px solid var(--line-hairline)',
            borderRadius: 4,
            color: 'var(--text-primary)',
            padding: '6px 8px',
            fontSize: 12,
          }}
        />
        <button
          onClick={() => void send()}
          disabled={!sessionId || loading}
          style={{ background: 'var(--accent-red)', color: '#ffffff', border: 'none', borderRadius: 4, padding: '6px 10px', fontSize: 12, fontWeight: 600 }}
        >
          Send
        </button>
      </div>
    </div>
  );
}
