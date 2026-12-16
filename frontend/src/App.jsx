import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft, ArrowLeft, ArrowRight, ArrowUpRight, AudioLines, Bell, Check, ChevronDown,
  CircleHelp, Clock3, CreditCard, FileText, Headphones, Home as HomeIcon, LockKeyhole,
  Mic, Plus, ScanLine, Send, Shield, ShieldAlert, ShieldCheck, Smartphone, Sparkles,
  UserRound, Wallet, X,
} from "lucide-react";
import { useLanguage } from "./context/LanguageContext.jsx";
import { languages } from "./i18n.js";
import * as api from "./api/index.js";

const money = (value) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value || 0);
const formatClock = (seconds) => `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;

function LanguageSelect({ compact = false }) {
  const { lang, setLang, t } = useLanguage();
  return (
    <label className={`language-select ${compact ? "language-select-compact" : ""}`}>
      <span className="sr-only">{t.language}</span>
      <ChevronDown size={14} aria-hidden="true" />
      <select value={lang} onChange={(event) => setLang(event.target.value)} aria-label={t.language}>
        {languages.map((item) => <option key={item.code} value={item.code}>{compact ? item.native : item.label}</option>)}
      </select>
    </label>
  );
}

function DemoTag({ children }) {
  return <span className="demo-tag"><span className="demo-dot" />{children}</span>;
}

function HomeScreen({ user, transactions, metrics, onEmergency }) {
  const { t } = useLanguage();
  return (
    <main className="home-screen">
      <header className="home-header">
        <div className="brand-lockup">
          <div className="brand-mark"><ShieldCheck size={21} strokeWidth={2.5} /></div>
          <div><div className="brand-name">RakShak <span>AI</span></div><div className="brand-subtitle">{t.brandSubtitle}</div></div>
        </div>
        <div className="header-actions"><LanguageSelect compact /><button className="icon-button light-icon" aria-label={t.notifications}><Bell size={19} /></button></div>
      </header>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t.hello}</p>
          <h1>{user?.name?.split(" ")[0] || t.name}<span className="wave"> ✦</span></h1>
          <p className="welcome-note">{t.safe}</p>
        </div>
        <button className="avatar" aria-label={t.profile}><UserRound size={21} /></button>
      </section>
      <section className="wallet-card">
        <div className="wallet-top"><span><Wallet size={16} /> {t.wallet}</span><span className="balance-dots">•••</span></div>
        <div className="balance">{money(user?.wallet_balance)}</div>
        <div className="wallet-bottom"><span className="account-pill"><span className="green-pulse" /> Paytm Payments Bank</span><button className="add-money"><Plus size={15} />{t.addMoney}</button></div>
        <div className="wallet-decoration wallet-decoration-one" /><div className="wallet-decoration wallet-decoration-two" />
      </section>
      <section className="quick-section">
        <div className="section-heading"><h2>{t.quickActions}</h2><button className="more-button" aria-label={t.moreActions}><ArrowRight size={16} /></button></div>
        <div className="quick-grid">
          <QuickAction icon={<ScanLine />} label={t.scan} tone="lavender" />
          <QuickAction icon={<ArrowUpRight />} label={t.pay} tone="mint" />
          <QuickAction icon={<Smartphone />} label={t.recharge} tone="peach" />
          <QuickAction icon={<CreditCard />} label={t.account} tone="sky" />
        </div>
      </section>
      <section className="transactions-section">
        <div className="section-heading"><h2>{t.recent}</h2><button className="text-button">{t.seeAll}</button></div>
        <div className="transaction-list">
          {transactions.map((transaction, index) => <TransactionRow key={transaction.utr} transaction={transaction} index={index} />)}
        </div>
      </section>
      <section className="metric-strip">
        <div className="metric-icon"><Shield size={17} /></div>
        <div className="metric-copy"><strong>{t.metrics}</strong><span>{t.containment}: {Math.round((metrics?.containment_rate || 0) * 100)}%</span></div>
        <div className="metric-number">{metrics?.median_ttcf_sec ?? "—"}<small>{t.median}</small></div>
      </section>
      <button className="emergency-button" onClick={onEmergency}>
        <span className="emergency-icon"><ShieldAlert size={21} /></span>
        <span className="emergency-copy"><strong>{t.emergency}</strong><small>{t.emergencyHint}</small></span>
        <ArrowRight className="emergency-arrow" size={19} />
        <span className="button-pulse" />
      </button>
      <nav className="bottom-nav" aria-label={t.navigation}>
        <button className="nav-item nav-active"><HomeIcon size={18} /><span>{t.home}</span></button>
        <button className="nav-item"><ScanLine size={18} /><span>{t.scan}</span></button>
        <button className="nav-item"><CircleHelp size={18} /><span>{t.profile}</span></button>
      </nav>
      <div className="home-disclaimer"><DemoTag>{t.demoData}</DemoTag></div>
    </main>
  );
}

function QuickAction({ icon, label, tone }) {
  return <button className="quick-action"><span className={`quick-icon ${tone}`}>{icon}</span><span>{label}</span></button>;
}

function TransactionRow({ transaction, index }) {
  const { lang, t } = useLanguage();
  const received = index === 1;
  const locale = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" }[lang] || "en-IN";
  const date = new Date(transaction.ts).toLocaleDateString(locale, { day: "numeric", month: "short" });
  return (
    <div className="transaction-row">
      <div className={`transaction-icon transaction-icon-${index % 4}`}>{received ? <ArrowDownLeft size={18} /> : <ArrowUpRight size={18} />}</div>
      <div className="transaction-main"><strong>{transaction.payee_name}</strong><span>{date} · {t[String(transaction.category).toLowerCase()] || transaction.category}</span></div>
      <div className="transaction-amount"><strong className={received ? "amount-in" : ""}>{received ? "+" : "−"}{money(transaction.amount)}</strong><span>{transaction.status === "SUCCESS" ? t.sent : t.pendingStatus}</span></div>
    </div>
  );
}

const timelineItems = [
  { id: "freeze", icon: <LockKeyhole size={16} /> },
  { id: "trace", icon: <ScanLine size={16} /> },
  { id: "classify", icon: <Sparkles size={16} /> },
  { id: "dossier", icon: <FileText size={16} /> },
];

function VoiceScreen({ sessionId, startedAt, onBack, onReset }) {
  const { lang, t } = useLanguage();
  const [consented, setConsented] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [draft, setDraft] = useState("");
  const [reply, setReply] = useState("");
  const [state, setState] = useState("listening");
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [toolCalls, setToolCalls] = useState([]);
  const recognitionRef = useRef(null);
  const speechLang = languages.find((item) => item.code === lang)?.speech || "en-IN";

  useEffect(() => {
    const update = () => setElapsed(Math.floor((Date.now() - startedAt) / 1000));
    update();
    if (state === "done") return undefined;
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [startedAt, state]);

  useEffect(() => () => recognitionRef.current?.stop(), []);

  const statusByTimeline = useMemo(() => {
    if (!toolCalls.length) return timelineItems.map((item, index) => ({ ...item, status: state === "triaging" && index === 0 ? "running" : "pending" }));
    const matchedCall = (terms) => toolCalls.find((call) => terms.some((term) => call.name.toLowerCase().includes(term)));
    return timelineItems.map((item) => ({
      ...item,
      status: (() => {
        const call = matchedCall(item.id === "freeze" ? ["freeze"] : item.id === "trace" ? ["trace", "transaction"] : item.id === "classify" ? ["classify"] : ["dossier", "report"]);
        if (call) {
          const callStatus = String(call.status).toLowerCase();
          if (["done", "success", "completed"].includes(callStatus)) return "done";
          return ["running", "started", "in_progress"].includes(callStatus) ? "running" : "pending";
        }
        if (state === "done") return "done";
        if (state === "containing" && item.id === "freeze") return "running";
        if (state === "filing" && item.id === "dossier") return "running";
        return "pending";
      })(),
    }));
  }, [state, toolCalls]);

  const beginSpeech = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError(t.listeningError);
      return;
    }
    setError("");
    const recognition = new SpeechRecognition();
    recognition.lang = speechLang;
    recognition.interimResults = true;
    recognition.continuous = false;
    recognitionRef.current = recognition;
    setIsListening(true);
    recognition.onresult = (event) => {
      const text = Array.from(event.results).map((result) => result[0].transcript).join("");
      setDraft(text);
      if (event.results[event.results.length - 1].isFinal) {
        setTranscript(text);
        setIsListening(false);
      }
    };
    recognition.onerror = () => { setIsListening(false); setError(t.listeningError); };
    recognition.onend = () => setIsListening(false);
    try { recognition.start(); } catch { setIsListening(false); setError(t.listeningError); }
  };

  const submit = async (text = draft) => {
    const cleaned = text.trim();
    if (!cleaned || state === "triaging") return;
    recognitionRef.current?.stop();
    setTranscript(cleaned);
    setDraft("");
    setReply("");
    setError("");
    setState("triaging");
    try {
      const result = await api.sendAgentMessage({ session_id: sessionId, text: cleaned, lang });
      setReply(result.reply_text);
      setToolCalls(result.tool_calls || []);
      setState(result.state || "done");
    } catch {
      setError(t.apiError);
      setState("listening");
    }
  };

  const stateLabel = t[state] || t.listening;

  return (
    <main className="voice-screen">
      <header className="voice-header">
        <button className="icon-button back-button" onClick={onBack} aria-label={t.back}><ArrowLeft size={19} /></button>
        <div className="voice-title-lockup"><div className="mini-brand-mark"><ShieldCheck size={17} /></div><div><strong>{t.voiceTitle}</strong><span>{t.voiceSubtitle}</span></div></div>
        <LanguageSelect compact />
      </header>
      <div className="ttcf-card">
        <div className="ttcf-label"><span className="ttcf-live-dot" />{state === "done" ? t.done : t.live}</div>
        <div className="ttcf-clock">{formatClock(elapsed)}<span>{t.seconds}</span></div>
        <div className="ttcf-caption"><Clock3 size={13} /> {t.timeToContainment}</div>
      </div>

      {!consented ? (
        <section className="consent-card">
          <div className="consent-icon"><Headphones size={23} /></div>
          <span className="privacy-pill"><LockKeyhole size={12} /> {t.privacy}</span>
          <h1>{t.consentTitle}</h1>
          <p className="consent-main">{t.consentText}</p>
          <p className="consent-detail">{t.consentPrivacy}</p>
          <button className="allow-button" onClick={() => { setConsented(true); setError(""); }}>{t.allow}<ArrowRight size={17} /></button>
          <div className="consent-foot"><LockKeyhole size={13} /> {t.consentRule}</div>
        </section>
      ) : (
        <>
          <section className={`voice-center ${state === "done" ? "voice-center-done" : ""}`}>
            {state === "done" ? (
              <div className="success-orb"><Check size={36} /></div>
            ) : (
              <button className={`mic-orb ${isListening ? "mic-orb-active" : ""}`} onClick={isListening ? () => recognitionRef.current?.stop() : beginSpeech} aria-label={isListening ? t.stopVoice : t.startVoice}>
                <span className="orb-ring orb-ring-one" /><span className="orb-ring orb-ring-two" />
                {isListening ? <AudioLines size={31} /> : <Mic size={31} />}
                <span className="mic-orb-small"><span className={isListening ? "listening-dot" : ""} /></span>
              </button>
            )}
            <div className="listening-state"><span className={`state-indicator ${state}`} />{state === "done" ? t.successTitle : stateLabel}</div>
            <p className="listening-hint">{state === "done" ? t.successHint : t.listeningHint}</p>
          </section>
          <section className="conversation-card">
            <div className="conversation-heading"><span>{t.transcript}</span>{transcript && <span className="transcript-live"><span />{t.done}</span>}</div>
            <div className={transcript || (isListening && draft) ? "transcript-text" : "transcript-placeholder"}>{transcript || (isListening ? draft || t.listening : "—")}</div>
            <div className="agent-reply">
              <div className="agent-avatar"><Sparkles size={15} /></div>
              <div><strong>{t.agentReply}</strong><p>{reply || t.waiting}</p></div>
            </div>
            {error && <p className="inline-error">{error}</p>}
            <div className="message-entry">
              <input value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => event.key === "Enter" && submit()} placeholder={t.typePlaceholder} aria-label={t.typePlaceholder} />
              <button className="send-button" onClick={() => submit()} disabled={!draft.trim() || state === "triaging"} aria-label={t.send}><Send size={16} /></button>
            </div>
            {!transcript && <button className="sample-button" onClick={() => submit(t.sampleText)} disabled={state === "triaging"}><Sparkles size={13} /> {t.sample}</button>}
          </section>
          <section className="timeline-card">
            <div className="timeline-title-row"><h2>{t.timeline}</h2><span className={`session-state session-${state}`} aria-label={t.sessionLabel}>{stateLabel}</span></div>
            <div className="timeline">
              {timelineItems.map((item, index) => {
                const timeline = statusByTimeline[index];
                return <TimelineStep key={item.id} item={item} status={timeline.status} isLast={index === timelineItems.length - 1} />;
              })}
            </div>
          </section>
          {state === "done" && <button className="new-report-button" onClick={onReset}>{t.startAgain}<ArrowRight size={16} /></button>}
        </>
      )}
      <div className="voice-disclaimer"><DemoTag>{t.demoLabel}</DemoTag><span>{t.audioDisclaimer}</span></div>
    </main>
  );
}

function TimelineStep({ item, status, isLast }) {
  const { t } = useLanguage();
  const labels = { freeze: t.freeze, trace: t.trace, classify: t.classify, dossier: t.dossier };
  const statuses = { pending: t.pending, running: t.running, done: t.done };
  return (
    <div className={`timeline-step step-${status}`}>
      <div className="timeline-rail"><div className="timeline-node">{status === "done" ? <Check size={13} /> : item.icon}</div>{!isLast && <div className="timeline-line" />}</div>
      <div className="timeline-step-copy"><strong>{labels[item.id]}</strong><span>{status === "done" ? `✓ ${statuses.done}` : statuses[status]}</span></div>
      {status === "running" && <span className="step-spinner" />}
    </div>
  );
}

export default function App() {
  const { t } = useLanguage();
  const [screen, setScreen] = useState("home");
  const [user, setUser] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [session, setSession] = useState(null);
  const [startedAt, setStartedAt] = useState(0);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    Promise.all([api.getUser(), api.getTransactions(5), api.getMetrics()])
      .then(([userData, transactionData, metricsData]) => {
        setUser(userData); setTransactions(transactionData); setMetrics(metricsData);
      })
      .catch(() => setLoadError(t.loadError));
  }, [t.loadError]);

  const startEmergency = () => {
    setSession(globalThis.crypto?.randomUUID?.() || `demo-${Date.now()}`);
    setStartedAt(Date.now());
    setScreen("voice");
  };
  const resetSession = () => {
    setSession(globalThis.crypto?.randomUUID?.() || `demo-${Date.now()}`);
    setStartedAt(Date.now());
    setScreen("voice");
  };

  return (
    <div className="app-backdrop">
      <div className="phone-shell">
        {screen === "home"
          ? <HomeScreen user={user} transactions={transactions} metrics={metrics} onEmergency={startEmergency} />
          : <VoiceScreen key={session} sessionId={session} startedAt={startedAt} onBack={() => setScreen("home")} onReset={resetSession} />}
        {loadError && <div className="load-error"><X size={15} />{loadError}</div>}
      </div>
      <div className="desktop-footnote"><ShieldCheck size={14} /> RakShak AI · {t.demoLabel}</div>
    </div>
  );
}
