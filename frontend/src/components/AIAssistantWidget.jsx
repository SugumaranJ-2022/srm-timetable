import React, { useState, useEffect, useRef } from 'react';
import { aiAssistantApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  Bot,
  Send,
  X,
  Cpu,
  MessageSquare,
  ChevronDown,
  RefreshCw,
  User,
  CheckCircle2,
  Clock,
  HelpCircle,
  Maximize2,
  Minimize2
} from 'lucide-react';

const SUGGESTED_PROMPTS = [
  "Today which day order follows?",
  "What is the next period?",
  "Which classrooms are available right now?",
  "Show free faculty members right now",
  "Are there any timetable conflicts or room shortages?",
  "Summarize faculty workload distribution"
];

const renderInlineParts = (text) => {
  const parts = text.split(/(\*\*.*?\*\*|`.*?`|\*.*?\*)/g);
  return parts.map((part, pIdx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={pIdx} className="font-bold text-slate-900 dark:text-white">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={pIdx} className="bg-brand-50 dark:bg-slate-900 px-1.5 py-0.5 rounded font-mono text-[11px] text-brand-700 dark:text-brand-300">{part.slice(1, -1)}</code>;
    }
    if (part.startsWith('*') && part.endsWith('*')) {
      return <em key={pIdx} className="italic text-slate-600 dark:text-slate-300">{part.slice(1, -1)}</em>;
    }
    return <span key={pIdx}>{part}</span>;
  });
};

const renderFormattedMessage = (text, isUser = false) => {
  if (!text) return null;
  if (isUser) {
    return <div className="leading-relaxed whitespace-pre-wrap">{text}</div>;
  }

  const lines = text.split('\n');
  return lines.map((line, lIdx) => {
    const trimmed = line.trim();
    if (trimmed === '') {
      return <div key={lIdx} className="h-2" />;
    }

    // Bullet points (- ... or • ...)
    if (trimmed.startsWith('- ') || trimmed.startsWith('• ')) {
      const content = trimmed.slice(2);
      return (
        <div key={lIdx} className="flex items-start gap-2 pl-1.5 py-0.5 leading-relaxed">
          <span className="w-1.5 h-1.5 rounded-full bg-brand-500 dark:bg-brand-400 mt-2 shrink-0" />
          <div className="flex-1 text-slate-700 dark:text-slate-200">{renderInlineParts(content)}</div>
        </div>
      );
    }

    // Highlighted headings / callout lines
    if (trimmed.startsWith('📅') || trimmed.startsWith('▶️')) {
      return (
        <div key={lIdx} className="mt-1 mb-1 px-2.5 py-1.5 rounded-xl bg-brand-500/10 dark:bg-brand-500/15 border-l-3 border-brand-500 text-brand-800 dark:text-brand-200 font-semibold text-xs md:text-[13px]">
          {renderInlineParts(trimmed)}
        </div>
      );
    }

    if (trimmed.startsWith('⏭️') || trimmed.startsWith('✅')) {
      return (
        <div key={lIdx} className="mt-1 mb-1 px-2.5 py-1.5 rounded-xl bg-emerald-500/10 dark:bg-emerald-500/15 border-l-3 border-emerald-500 text-emerald-800 dark:text-emerald-200 font-semibold text-xs md:text-[13px]">
          {renderInlineParts(trimmed)}
        </div>
      );
    }

    if (trimmed.startsWith('📌') || trimmed.startsWith('⚠️')) {
      return (
        <div key={lIdx} className="mt-1.5 mb-1 px-2.5 py-1.5 rounded-xl bg-amber-500/10 dark:bg-amber-500/15 border-l-3 border-amber-500 text-amber-800 dark:text-amber-200 font-semibold text-xs md:text-[13px]">
          {renderInlineParts(trimmed)}
        </div>
      );
    }

    // Subheadings like "**Full Day Lineup:**" or "**1. [HIGH] ...**:"
    if ((trimmed.startsWith('**') && (trimmed.endsWith(':') || trimmed.endsWith(':**'))) || trimmed.startsWith('### ')) {
      const cleanHeading = trimmed.startsWith('### ') ? trimmed.slice(4) : trimmed;
      return (
        <div key={lIdx} className="mt-2 mb-1 text-xs font-extrabold uppercase tracking-wide text-indigo-600 dark:text-indigo-400">
          {renderInlineParts(cleanHeading)}
        </div>
      );
    }

    return (
      <div key={lIdx} className="leading-relaxed text-slate-700 dark:text-slate-200">
        {renderInlineParts(trimmed)}
      </div>
    );
  });
};

const AIAssistantWidget = () => {
  const { user } = useAuth();
  const [isOpen, setIsOpen] = useState(false);
  const [isExpanded, setIsExpanded] = useState(false);
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      sender_role: 'assistant',
      message: `📅 **Hello ${user?.name || user?.email?.split('@')[0] || 'there'}! I am your SRM AI Academic Scheduling Assistant.**\nAsk me a question below or click any prompt above to get started.`,
      timestamp: new Date().toISOString(),
      tool_called: null
    }
  ]);
  const [inputValue, setInputValue] = useState('');
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    if (isOpen) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
      inputRef.current?.focus();
    }
  }, [isOpen, messages]);

  const handleSendMessage = async (textToSend) => {
    const text = textToSend || inputValue.trim();
    if (!text || loading) return;

    const userMsg = {
      id: `usr_${Date.now()}`,
      sender_role: 'user',
      message: text,
      timestamp: new Date().toISOString()
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputValue('');
    setLoading(true);

    try {
      const response = await aiAssistantApi.chat(text, conversationId);
      if (response.conversation_id) {
        setConversationId(response.conversation_id);
      }

      const replyContent = response.reply || response.content || response.message || '';
      const toolName = response.tool_called || response.tool_executed || null;

      const assistantMsg = {
        id: `ast_${Date.now()}`,
        sender_role: 'assistant',
        message: replyContent,
        timestamp: new Date().toISOString(),
        tool_called: toolName
      };

      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      console.error('AI chat error:', err);
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          sender_role: 'assistant',
          message: 'Sorry, I encountered an issue accessing the academic database tools. Please try again.',
          timestamp: new Date().toISOString(),
          isError: true
        }
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const resetChat = () => {
    setConversationId(null);
    setMessages([
      {
        id: 'welcome',
        sender_role: 'assistant',
        message: `Chat session reset. Ask me anything about SRM academic schedules, room occupancy, or timetable generation.`,
        timestamp: new Date().toISOString(),
        tool_called: null
      }
    ]);
  };

  return (
    <>
      {/* Floating Launcher Button */}
      {!isOpen && (
        <button
          onClick={() => setIsOpen(true)}
          className="fixed bottom-6 right-6 z-40 flex items-center gap-2.5 px-4 py-3 bg-gradient-to-r from-brand-600 via-indigo-600 to-purple-600 hover:from-brand-500 hover:to-purple-500 text-white rounded-full shadow-2xl shadow-indigo-600/40 hover:scale-105 active:scale-95 transition-all duration-300 group border border-white/20"
          title="SRM AI Academic Assistant"
        >
          <div className="relative">
            <Bot className="w-5 h-5 text-white" />
            <span className="absolute -top-1 -right-1 w-2.5 h-2.5 bg-green-400 rounded-full ring-2 ring-white animate-ping" />
          </div>
          <span className="text-sm font-bold tracking-wide">AI Assistant</span>
        </button>
      )}

      {/* Slide-out / Floating Chat Window */}
      {isOpen && (
        <div
          className={`fixed bottom-6 right-6 z-50 flex flex-col bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl shadow-2xl overflow-hidden transition-all duration-300 backdrop-blur-xl ${isExpanded
            ? 'w-[90vw] md:w-[680px] h-[85vh] max-h-[800px]'
            : 'w-[92vw] sm:w-[420px] h-[580px] max-h-[90vh]'
            }`}
        >
          {/* Header */}
          <div className="p-4 bg-gradient-to-r from-brand-600 via-indigo-600 to-purple-700 text-white flex items-center justify-between shrink-0 shadow-md">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-2xl bg-white/20 backdrop-blur-md flex items-center justify-center border border-white/30 shadow-inner">
                <Bot className="w-5 h-5 text-white" />
              </div>
              <div>
                <div className="flex items-center gap-1.5">
                  <h3 className="font-extrabold text-sm leading-tight tracking-wide">SRM Academic AI</h3>
                  <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-green-400/25 text-green-200 border border-green-300/30">
                    Online
                  </span>
                </div>
                <p className="text-[11px] text-indigo-100 opacity-90">Natural Language DB Optimization</p>
              </div>
            </div>

            <div className="flex items-center gap-1">
              <button
                onClick={resetChat}
                className="p-1.5 rounded-xl text-white/80 hover:text-white hover:bg-white/10 transition-colors"
                title="New conversation"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
              <button
                onClick={() => setIsExpanded(!isExpanded)}
                className="p-1.5 rounded-xl text-white/80 hover:text-white hover:bg-white/10 transition-colors hidden sm:block"
                title={isExpanded ? "Collapse" : "Expand"}
              >
                {isExpanded ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
              </button>
              <button
                onClick={() => setIsOpen(false)}
                className="p-1.5 rounded-xl text-white/80 hover:text-white hover:bg-white/10 transition-colors"
                title="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

          {/* Quick Suggestion Prompts List */}
          <div className="px-3 py-2 bg-slate-50 dark:bg-slate-950/60 border-b border-slate-200 dark:border-slate-800/80 max-h-28 overflow-y-auto scrollbar-thin">
            <div className="text-[10px] font-bold text-indigo-600 dark:text-indigo-400 uppercase tracking-wider mb-1.5 pl-0.5">
              Prompts:
            </div>
            <div className="flex flex-wrap gap-1.5">
              {SUGGESTED_PROMPTS.map((p, idx) => (
                <button
                  key={idx}
                  onClick={() => handleSendMessage(p)}
                  disabled={loading}
                  className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-brand-50 hover:text-brand-600 dark:hover:bg-slate-700/80 dark:hover:text-brand-400 border border-slate-200 dark:border-slate-700 transition-all shadow-xs text-left"
                >
                  {idx + 1}. {p}
                </button>
              ))}
            </div>
          </div>

          {/* Message List */}
          <div className="flex-1 p-4 overflow-y-auto space-y-4 bg-slate-50/50 dark:bg-slate-900/40">
            {messages.map((m) => {
              const isUser = m.sender_role === 'user';
              return (
                <div
                  key={m.id}
                  className={`flex gap-2.5 ${isUser ? 'justify-end' : 'justify-start'}`}
                >
                  {!isUser && (
                    <div className="w-7 h-7 rounded-xl bg-gradient-to-tr from-brand-600 to-indigo-600 flex items-center justify-center text-white shrink-0 shadow-xs mt-0.5">
                      <Cpu className="w-4 h-4" />
                    </div>
                  )}

                  <div className={`max-w-[85%] space-y-1 ${isUser ? 'items-end' : 'items-start'}`}>
                    <div
                      className={`p-3.5 rounded-2xl text-xs md:text-sm leading-relaxed ${isUser
                        ? 'bg-gradient-to-r from-brand-600 to-indigo-600 text-white rounded-tr-xs shadow-md shadow-brand-600/10'
                        : m.isError
                          ? 'bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-800 rounded-tl-xs'
                          : 'bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-200 border border-slate-200 dark:border-slate-700/80 rounded-tl-xs shadow-xs'
                        }`}
                    >
                      <div className="font-sans space-y-0.5">{renderFormattedMessage(m.message, isUser)}</div>

                      {/* Tool tag indicator */}
                      {m.tool_called && (
                        <div className="mt-2.5 pt-2 border-t border-slate-200/50 dark:border-slate-700/50 flex items-center gap-1.5 text-[10px] text-brand-600 dark:text-brand-400 font-semibold">
                          <CheckCircle2 className="w-3 h-3 text-green-500" />
                          <span>Tool executed: <code className="bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded font-mono">{m.tool_called}</code></span>
                        </div>
                      )}
                    </div>

                    <span className="text-[10px] text-slate-400 dark:text-slate-500 px-1 block">
                      {new Date(m.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </span>
                  </div>

                  {isUser && (
                    <div className="w-7 h-7 rounded-xl bg-slate-200 dark:bg-slate-700 flex items-center justify-center text-slate-650 dark:text-slate-200 shrink-0 shadow-xs mt-0.5">
                      <User className="w-4 h-4" />
                    </div>
                  )}
                </div>
              );
            })}

            {loading && (
              <div className="flex gap-2.5 items-center text-slate-400 dark:text-slate-500 text-xs">
                <div className="w-7 h-7 rounded-xl bg-gradient-to-tr from-brand-600 to-indigo-600 flex items-center justify-center text-white shrink-0 animate-pulse">
                  <Cpu className="w-4 h-4" />
                </div>
                <div className="flex items-center gap-1.5 px-3 py-2 bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700/80 shadow-xs">
                  <span className="w-1.5 h-1.5 rounded-full bg-brand-500 animate-bounce" />
                  <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-bounce [animation-delay:0.2s]" />
                  <span className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce [animation-delay:0.4s]" />
                  <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 ml-1">Analyzing university schedule...</span>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Footer Input Bar */}
          <div className="p-3 bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800">
            <div className="flex items-center gap-2 bg-slate-100 dark:bg-slate-800/80 rounded-2xl p-1.5 border border-slate-200 dark:border-slate-700/80 focus-within:ring-2 focus-within:ring-brand-500/50">
              <input
                ref={inputRef}
                type="text"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask about Day Orders, room availability, schedules..."
                className="flex-1 bg-transparent px-3 py-1.5 text-xs md:text-sm text-slate-850 dark:text-white placeholder-slate-400 focus:outline-none"
                disabled={loading}
              />
              <button
                onClick={() => handleSendMessage()}
                disabled={!inputValue.trim() || loading}
                className="p-2 rounded-xl bg-brand-600 hover:bg-brand-500 text-white disabled:opacity-40 disabled:hover:bg-brand-600 transition-all shadow-md shadow-brand-600/20 active:scale-95"
              >
                <Send className="w-4 h-4" />
              </button>
            </div>
            <p className="text-[9px] text-center text-slate-400 dark:text-slate-500 mt-1.5">
              Powered by SRM CP-SAT Constraint Engine & Academic Knowledge Graph
            </p>
          </div>
        </div>
      )}
    </>
  );
};

export default AIAssistantWidget;
