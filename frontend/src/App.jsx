import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft, ArrowLeft, ArrowRight, ArrowUpRight, AudioLines, Bell, Check, ChevronDown,
  Clock3, Database, FileText, Headphones, Home as HomeIcon, LockKeyhole,
  Mic, Newspaper, Plus, RotateCcw, ScanLine, Send, Shield, ShieldAlert, ShieldCheck, Smartphone, Sparkles,
  Store, UserRound, Wallet, WifiOff, X,
} from "lucide-react";
import { useLanguage } from "./context/LanguageContext.jsx";
import { languages } from "./i18n.js";
import * as api from "./api/index.js";
import DossierScreen from "./screens/DossierScreen.jsx";
import PrivacyScreen from "./screens/PrivacyScreen.jsx";
import SendMoneyScreen from "./screens/SendMoneyScreen.jsx";
import SoundboxScreen from "./screens/SoundboxScreen.jsx";

const ScanScreen = lazy(() => import("./screens/ScanScreen.jsx"));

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

function HomeScreen({
  user, transactions, metrics, loading, onEmergency, onScan, onSendMoney, onSoundbox, onPrivacy, onReset,
}) {
  const { t } = useLanguage();
  return (
    <main className="home-screen">
      <header className="home-header">
        <div className="brand-lockup">
          <div className="brand-mark"><ShieldCheck size={21} strokeWidth={2.5} /></div>
          <div><div className="brand-name">RakShak <span>AI</span></div><div className="brand-subtitle">{t.brandSubtitle}</div></div>
        </div>
        <div className="header-actions">
          <LanguageSelect compact />
          <button className="icon-button light-icon" onClick={onReset} aria-label={t.resetDemo} title={t.resetDemo}><RotateCcw size={16} /></button>
          <button className="icon-button light-icon" aria-label={t.notifications}><Bell size={19} /></button>
        </div>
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
        <div className="balance">{loading ? <span className="skeleton-inline skeleton-balance" /> : money(user?.wallet_balance)}</div>
        <div className="wallet-bottom"><span className="account-pill"><span className="green-pulse" /> Paytm Payments Bank</span><button className="add-money"><Plus size={15} />{t.addMoney}</button></div>
        <div className="wallet-decoration wallet-decoration-one" /><div className="wallet-decoration wallet-decoration-two" />
      </section>
      <section className="quick-section">
        <div className="section-heading"><h2>{t.quickActions}</h2><button className="more-button" aria-label={t.moreActions}><ArrowRight size={16} /></button></div>
        <div className="quick-grid">
          <QuickAction icon={<ScanLine />} label={t.scan} tone="lavender" onClick={onScan} />
          <QuickAction icon={<ArrowUpRight />} label={t.pay} tone="mint" onClick={onSendMoney} />
          <QuickAction icon={<Smartphone />} label={t.recharge} tone="peach" />
          <QuickAction icon={<Store />} label={t.soundboxTitle} tone="sky" onClick={onSoundbox} />
        </div>
      </section>
      <button className="emergency-button" onClick={onEmergency}>
        <span className="emergency-icon"><ShieldAlert size={21} /></span>
        <span className="emergency-copy"><strong>{t.emergency}</strong><small>{t.emergencyHint}</small></span>
        <ArrowRight className="emergency-arrow" size={19} />
        <span className="button-pulse" />
      </button>
      <DailyScamBriefing />
      <section className="transactions-section">
        <div className="section-heading"><h2>{t.recent}</h2><button className="text-button">{t.seeAll}</button></div>
        {loading ? <TransactionSkeleton /> : <div className="transaction-list">
          {transactions.map((transaction, index) => <TransactionRow key={transaction.utr} transaction={transaction} index={index} />)}
        </div>}
      </section>
      <section className="metric-strip">
        <div className="metric-icon"><Shield size={17} /></div>
        <div className="metric-copy"><strong>{t.metrics}</strong><span>{loading ? t.loading : `${t.containment}: ${Math.round((metrics?.containment_rate || 0) * 100)}%`}</span></div>
        <div className="metric-number">{metrics?.median_ttcf_sec ?? "—"}<small>{t.median}</small></div>
      </section>
      <nav className="bottom-nav" aria-label={t.navigation}>
        <button className="nav-item nav-active"><HomeIcon size={18} /><span>{t.home}</span></button>
        <button className="nav-item" onClick={onScan}><ScanLine size={18} /><span>{t.scan}</span></button>
        <button className="nav-item" onClick={onPrivacy}><Database size={18} /><span>{t.privacyShort}</span></button>
      </nav>
      <div className="home-disclaimer"><DemoTag>{t.demoData}</DemoTag></div>
    </main>
  );
}

function TransactionSkeleton() {
  return <div className="transaction-list skeleton-list">{[0, 1, 2].map((item) => <div className="skeleton-transaction" key={item}><span className="skeleton-circle" /><span className="skeleton-copy"><i /><i /></span><span className="skeleton-amount" /></div>)}</div>;
}

function QuickAction({ icon, label, tone, onClick = () => {} }) {
  return <button className="quick-action" onClick={onClick}><span className={`quick-icon ${tone}`}>{icon}</span><span>{label}</span></button>;
}

const briefingLanguages = languages.map((item) => ({
  code: item.speech,
  label: item.native,
}));

function DailyScamBriefing() {
  const { lang, t } = useLanguage();
  const selectedLocale = languages.find((item) => item.code === lang)?.speech || "en-IN";
  const [briefingLang, setBriefingLang] = useState(selectedLocale);
  const [briefing, setBriefing] = useState(null);
  const [audioUrl, setAudioUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [autoplay, setAutoplay] = useState(false);
  const [autoplayBlocked, setAutoplayBlocked] = useState(false);
  const audioRef = useRef(null);

  useEffect(() => {
    setBriefingLang(selectedLocale);
  }, [selectedLocale]);

  useEffect(() => {
    if (api.apiMode !== "api") {
      setBriefing(null);
      setAudioUrl("");
      return undefined;
    }
    let active = true;
    api.getLatestDailyBriefing(briefingLang)
      .then((result) => {
        if (!active) return;
        const latest = result?.available ? result.briefing : null;
        setBriefing(latest);
        setAudioUrl(latest?.audio_base64
          ? `data:${latest.audio_mime_type || "audio/mpeg"};base64,${latest.audio_base64}`
          : "");
      })
      .catch(() => {
        if (active) {
          setBriefing(null);
          setAudioUrl("");
        }
      });
    return () => { active = false; };
  }, [briefingLang]);

  useEffect(() => {
    if (!audioUrl || !autoplay || !audioRef.current) return;
    setAutoplayBlocked(false);
    audioRef.current.play().catch(() => setAutoplayBlocked(true));
    setAutoplay(false);
  }, [audioUrl, autoplay]);

  const stopPlayback = () => {
    audioRef.current?.pause();
    window.speechSynthesis?.cancel();
  };

  const chooseLanguage = (locale) => {
    stopPlayback();
    setBriefingLang(locale);
    setBriefing(null);
    setAudioUrl("");
    setError("");
    setAutoplayBlocked(false);
  };

  const generate = async () => {
    setLoading(true);
    setError("");
    setAutoplayBlocked(false);
    stopPlayback();
    try {
      const result = await api.generateDailyBriefing(briefingLang);
      setBriefing(result);
      const nextAudioUrl = result?.audio_base64
        ? `data:${result.audio_mime_type || "audio/mpeg"};base64,${result.audio_base64}`
        : "";
      setAudioUrl(nextAudioUrl);
      if (nextAudioUrl) {
        setAutoplay(true);
      } else if (
        result?.source === "mock"
        && result?.alert_text
        && window.speechSynthesis
        && typeof window.SpeechSynthesisUtterance === "function"
      ) {
        const selected = briefingLanguages.find((item) => item.code === briefingLang);
        const utterance = new SpeechSynthesisUtterance(result.alert_text);
        utterance.lang = selected?.code || "en-IN";
        window.speechSynthesis.speak(utterance);
      }
    } catch (requestError) {
      setError(
        import.meta.env.DEV && requestError?.message
          ? `${t.dailyBriefingError} (${requestError.message})`
          : t.dailyBriefingError,
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="daily-briefing-card" aria-labelledby="daily-briefing-title">
      <div className="daily-briefing-heading">
        <span className="daily-briefing-icon"><Newspaper size={17} /></span>
        <div>
          <h2 id="daily-briefing-title">{t.dailyBriefingTitle}</h2>
          <p>{t.dailyBriefingIntro}</p>
        </div>
        <span className={`briefing-mode briefing-mode-${api.apiMode}`}>
          {api.apiMode === "mock" ? "MOCK" : "LIVE"}
        </span>
      </div>
      <div className="briefing-language-toggle" role="group" aria-label={t.language}>
        {briefingLanguages.map((item) => (
          <button
            key={item.code}
            type="button"
            aria-pressed={briefingLang === item.code}
            className={briefingLang === item.code ? "briefing-language-active" : ""}
            onClick={() => chooseLanguage(item.code)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <button className="briefing-generate-button" type="button" onClick={generate} disabled={loading}>
        {loading ? <span className="button-spinner" /> : <AudioLines size={15} />}
        {loading
          ? t.generatingDailyBriefing
          : api.apiMode === "mock" ? t.simulateDailyBriefing : t.generateDailyBriefing}
      </button>
      {error && <p className="briefing-error" role="alert">{error}</p>}
      {briefing && (
        <div className="briefing-result" aria-live="polite">
          <div className="briefing-alert-text">{briefing.alert_text}</div>
          {briefing.source === "mock" && <span className="briefing-voice-note">{t.dailyBriefingPlayingMock}</span>}
          {audioUrl && (
            <div className="briefing-audio">
              <audio ref={audioRef} controls preload="none" src={audioUrl}>
                {t.dailyBriefingAudioHelp}
              </audio>
              {autoplayBlocked && <small>{t.dailyBriefingAudioHelp}</small>}
            </div>
          )}
          <h3>{t.dailyBriefingHeadlines}</h3>
          <ul className="briefing-headlines">
            {briefing.headlines?.map((headline, index) => (
              <li key={`${headline.title}-${index}`}>
                {headline.link
                  ? <a href={headline.link} target="_blank" rel="noreferrer">{headline.title}</a>
                  : <strong>{headline.title}</strong>}
                {headline.snippet && <p>{headline.snippet}</p>}
                {(headline.source || headline.date) && (
                  <small>{[headline.source, headline.date].filter(Boolean).join(" · ")}</small>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="briefing-disclaimer">{t.dailyBriefingDisclaimer}</p>
    </section>
  );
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
  { id: "freeze", icon: <LockKeyhole size={16} />, aliases: ["freeze_transfers", "freeze_outgoing", "freeze_outgoing_payments"] },
  { id: "revoke", icon: <LockKeyhole size={16} />, aliases: ["revoke_mandates", "revoke_autopay", "revoke_auto_pay"] },
  { id: "trace", icon: <ScanLine size={16} />, aliases: ["fetch_transaction", "trace_last_transaction"] },
  { id: "classify", icon: <Sparkles size={16} />, aliases: ["classify_fraud"] },
  { id: "dossier", icon: <FileText size={16} />, aliases: ["generate_dossier", "generate_dispute_dossier"] },
];

const demoScripts = [
  { label: "हिन्दी", lang: "hi", text: "भैया, गलती से QR स्कैन किया, 15,000 कट गए।" },
  { label: "Kanglish · ಕನ್ನಡ", lang: "kn", text: "Anna, QR scan maadide, ₹15,000 debit aaythu." },
  { label: "தமிழ்", lang: "ta", text: "அண்ணா, தவறுதலாக QR ஸ்கேன் செய்தேன், ₹15,000 கழிந்துவிட்டது." },
  { label: "English", lang: "en", text: "I scanned a QR by mistake and ₹15,000 was debited." },
];

const isCompletedTool = (status) => ["done", "success", "completed"].includes(String(status).toLowerCase());
const speechCodeFor = (code) => languages.find((item) => item.code === code)?.speech || "en-IN";

function VoiceScreen({ sessionId, startedAt, initialMessage = "", onBack, onReset, onFlowDone }) {
  const { lang, setLang, t } = useLanguage();
  const [consented, setConsented] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [draft, setDraft] = useState("");
  const [reply, setReply] = useState("");
  const [fraudType, setFraudType] = useState("");
  const [severity, setSeverity] = useState("");
  const [state, setState] = useState("listening");
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [speechNotice, setSpeechNotice] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [demoOpen, setDemoOpen] = useState(false);
  const [toolCalls, setToolCalls] = useState([]);
  const [completedTools, setCompletedTools] = useState([]);
  const [activeTool, setActiveTool] = useState("");
  const recognitionRef = useRef(null);
  const silenceTimeoutRef = useRef(null);
  const animationTimersRef = useRef([]);
  const submitLockRef = useRef(false);
  const latestSpeechTextRef = useRef("");
  const speechLang = speechCodeFor(lang);
  const SpeechRecognition = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;

  useEffect(() => {
    const update = () => setElapsed(Math.floor((Date.now() - startedAt) / 1000));
    update();
    if (state === "done") return undefined;
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [startedAt, state]);

  useEffect(() => () => {
    window.clearTimeout(silenceTimeoutRef.current);
    animationTimersRef.current.forEach(window.clearTimeout);
    recognitionRef.current?.stop();
    window.speechSynthesis?.cancel();
  }, []);

  const clearSilenceTimeout = () => {
    window.clearTimeout(silenceTimeoutRef.current);
    silenceTimeoutRef.current = null;
  };

  const armSilenceTimeout = (milliseconds = 12000) => {
    clearSilenceTimeout();
    silenceTimeoutRef.current = window.setTimeout(() => {
      recognitionRef.current?.stop();
      setIsListening(false);
      setSpeechNotice(t.speechSilence);
      silenceTimeoutRef.current = null;
    }, milliseconds);
  };

  const stopSpeech = () => {
    window.speechSynthesis?.cancel();
    setIsSpeaking(false);
  };

  const speakReply = (text, responseLang = lang) => {
    if (!text || !window.speechSynthesis || typeof window.SpeechSynthesisUtterance !== "function") return;
    window.speechSynthesis.cancel();
    const utterance = new window.SpeechSynthesisUtterance(text);
    utterance.lang = speechCodeFor(responseLang);
    const languagePrefix = utterance.lang.split("-")[0].toLowerCase();
    const voices = window.speechSynthesis.getVoices();
    utterance.voice = voices.find((voice) => voice.lang.toLowerCase() === utterance.lang.toLowerCase())
      || voices.find((voice) => voice.lang.toLowerCase().startsWith(`${languagePrefix}-`))
      || null;
    utterance.onstart = () => setIsSpeaking(true);
    utterance.onend = () => setIsSpeaking(false);
    utterance.onerror = () => setIsSpeaking(false);
    setIsSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };

  const animateToolCalls = async (calls) => {
    setToolCalls(calls);
    setCompletedTools([]);
    setActiveTool("");
    for (const call of calls) {
      if (!call?.name) continue;
      setActiveTool(call.name);
      if (!isCompletedTool(call.status)) break;
      await new Promise((resolve) => {
        const timer = window.setTimeout(resolve, 280);
        animationTimersRef.current.push(timer);
      });
      setCompletedTools((previous) => previous.includes(call.name) ? previous : [...previous, call.name]);
      setActiveTool("");
    }
  };

  const submit = async (text = draft, messageLang = lang) => {
    const cleaned = text.trim();
    if (!cleaned || submitLockRef.current) return;
    submitLockRef.current = true;
    stopSpeech();
    clearSilenceTimeout();
    recognitionRef.current?.stop();
    setIsListening(false);
    latestSpeechTextRef.current = "";
    setTranscript(cleaned);
    setDraft("");
    setReply("");
    setFraudType("");
    setSeverity("");
    setToolCalls([]);
    setCompletedTools([]);
    setActiveTool("");
    setError("");
    setSpeechNotice("");
    setState("triaging");
    try {
      const result = await api.sendAgentMessage({ session_id: sessionId, text: cleaned, lang: messageLang });
      setReply(result.reply_text || "");
      setFraudType(result.fraud_type || "");
      setSeverity(result.severity || "");
      speakReply(result.reply_text, result.lang || messageLang);
      await animateToolCalls(Array.isArray(result.tool_calls) ? result.tool_calls : []);
      const nextState = result.state || "done";
      setState(nextState);
      if (nextState === "done") {
        onFlowDone?.({
          sessionId,
          fraudType: result.fraud_type || "",
          severity: result.severity || "",
          transcript: cleaned,
          finalTtcf: Math.floor((Date.now() - startedAt) / 1000),
        });
      }
    } catch (requestError) {
      setError(
        import.meta.env.DEV && requestError?.message
          ? `${t.apiError} (${requestError.message})`
          : t.apiError,
      );
      setState("listening");
    } finally {
      submitLockRef.current = false;
    }
  };

  const beginSpeech = () => {
    if (!SpeechRecognition) {
      setSpeechNotice(t.speechUnsupported);
      return;
    }
    clearSilenceTimeout();
    setError("");
    setSpeechNotice("");
    setTranscript("");
    setDraft("");
    latestSpeechTextRef.current = "";
    const recognition = new SpeechRecognition();
    recognitionRef.current = recognition;
    recognition.lang = speechLang;
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.onstart = () => {
      setIsListening(true);
      armSilenceTimeout();
    };
    recognition.onspeechstart = clearSilenceTimeout;
    recognition.onspeechend = () => armSilenceTimeout(1800);
    recognition.onresult = (event) => {
      clearSilenceTimeout();
      const finalParts = [];
      const interimParts = [];
      Array.from(event.results).forEach((result) => {
        const words = result[0]?.transcript?.trim();
        if (!words) return;
        (result.isFinal ? finalParts : interimParts).push(words);
      });
      const finalText = finalParts.join(" ").trim();
      const interimText = interimParts.join(" ").trim();
      const liveText = [finalText, interimText].filter(Boolean).join(" ");
      latestSpeechTextRef.current = liveText;
      setTranscript(liveText);
      setDraft(liveText);
      if (event.results[event.results.length - 1]?.isFinal && finalText) {
        setIsListening(false);
        clearSilenceTimeout();
        submit(finalText, lang);
      } else {
        armSilenceTimeout();
      }
    };
    recognition.onerror = (event) => {
      clearSilenceTimeout();
      setIsListening(false);
      const message = event.error === "not-allowed" || event.error === "service-not-allowed"
        ? t.speechPermissionDenied
        : event.error === "no-speech" ? t.speechNoSpeech : t.speechError;
      setSpeechNotice(message);
    };
    recognition.onend = () => {
      clearSilenceTimeout();
      setIsListening(false);
      recognitionRef.current = null;
      if (!submitLockRef.current && latestSpeechTextRef.current) setDraft(latestSpeechTextRef.current);
    };
    setIsListening(true);
    armSilenceTimeout();
    try {
      recognition.start();
    } catch {
      clearSilenceTimeout();
      setIsListening(false);
      setSpeechNotice(t.speechError);
    }
  };

  const handleMicTap = () => {
    if (isSpeaking) {
      stopSpeech();
      beginSpeech();
      return;
    }
    if (isListening) {
      const partialText = latestSpeechTextRef.current;
      clearSilenceTimeout();
      recognitionRef.current?.stop();
      setIsListening(false);
      if (partialText) setDraft(partialText);
      return;
    }
    beginSpeech();
  };

  const statusByTimeline = useMemo(() => timelineItems.map((item) => {
    const call = toolCalls.find((tool) => item.aliases.some((alias) => String(tool.name).toLowerCase().includes(alias)));
    if (!call) return { ...item, status: "pending" };
    if (completedTools.includes(call.name)) return { ...item, status: "done" };
    const callStatus = String(call.status).toLowerCase();
    if (activeTool === call.name || ["running", "started", "in_progress"].includes(callStatus)) return { ...item, status: "running" };
    return { ...item, status: "pending" };
  }), [activeTool, completedTools, toolCalls]);

  const stateLabel = isSpeaking ? t.speaking : t[state] || t.listening;
  const fraudLabel = fraudType ? t[`fraud_${fraudType}`] || fraudType.replaceAll("_", " ") : "";
  const severityLabel = severity ? t[`severity_${severity.toLowerCase()}`] || severity : "";
  const fallbackMessage = speechNotice || (!SpeechRecognition ? t.speechUnsupported : "");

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
          <button className="allow-button" onClick={() => { setConsented(true); setError(""); if (initialMessage) setDraft(initialMessage); }}>{t.allow}<ArrowRight size={17} /></button>
          <div className="consent-foot"><LockKeyhole size={13} /> {t.consentRule}</div>
        </section>
      ) : (
        <>
          <section className={`voice-center ${state === "done" ? "voice-center-done" : ""}`}>
            <button
              className={`mic-orb ${isListening ? "mic-orb-active" : ""} ${isSpeaking ? "mic-orb-speaking" : ""} ${state === "done" ? "mic-orb-success" : ""}`}
              onClick={handleMicTap}
              disabled={!isSpeaking && state === "triaging"}
              aria-label={isSpeaking ? t.interruptSpeech : isListening ? t.stopVoice : t.startVoice}
            >
              <span className="orb-ring orb-ring-one" /><span className="orb-ring orb-ring-two" />
              {isSpeaking || isListening ? <AudioLines size={31} /> : state === "done" ? <Check size={31} /> : <Mic size={31} />}
              <span className={`mic-orb-small ${isSpeaking ? "mic-speaking-badge" : ""}`}><span className={isListening || isSpeaking ? "listening-dot" : ""} /></span>
            </button>
            <div className="listening-state"><span className={`state-indicator ${state} ${isSpeaking ? "speaking-indicator" : ""}`} />{state === "done" && !isSpeaking ? t.successTitle : stateLabel}</div>
            <p className="listening-hint">{isSpeaking ? t.speakingHint : state === "done" ? t.successHint : t.listeningHint}</p>
          </section>
          {fallbackMessage && <div className="fallback-notice"><Mic size={14} /><span>{fallbackMessage} {t.textFallback}</span></div>}
          <section className="conversation-card">
            <div className="conversation-heading"><span>{t.transcript}</span>{transcript && <span className="transcript-live"><span />{isListening ? t.listening : t.done}</span>}</div>
            <div className={transcript || draft ? "transcript-text" : "transcript-placeholder"}>{transcript || draft || "—"}</div>
            <div className="agent-reply">
              <div className={`agent-avatar ${isSpeaking ? "agent-avatar-speaking" : ""}`}><Sparkles size={15} /></div>
              <div className="agent-message">
                <strong>{t.agentReply}</strong>
                <p>{reply || t.waiting}</p>
                {(fraudLabel || severityLabel) && <div className="risk-chips">
                  {fraudLabel && <span className="fraud-chip"><Sparkles size={11} />{t.incidentType}: {fraudLabel}</span>}
                  {severityLabel && <span className={`severity-chip severity-${severity.toLowerCase()}`}>{t.severityLabel}: {severityLabel}</span>}
                </div>}
              </div>
            </div>
            {error && <p className="inline-error">{error}</p>}
            <div className="message-entry">
              <input value={draft} onChange={(event) => { setDraft(event.target.value); setTranscript(""); }} onKeyDown={(event) => event.key === "Enter" && submit()} placeholder={t.typePlaceholder} aria-label={t.typePlaceholder} />
              <button className="send-button" onClick={() => submit()} disabled={!draft.trim() || state === "triaging"} aria-label={t.send}><Send size={16} /></button>
            </div>
            <button className="sample-button" onClick={() => setDemoOpen(true)} disabled={state === "triaging"}><Sparkles size={13} /> {t.demoScriptOpen}</button>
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
          {state === "done" && (
            <>
              <div className="ttcf-success-banner">
                <div className="success-banner-icon"><Check size={17} /></div>
                <div className="success-banner-copy"><strong>{t.successTitle}</strong><span>{t.successHint}</span></div>
                <div className="success-final-time"><small>{t.finalTtcf}</small><strong>{formatClock(elapsed)}</strong></div>
              </div>
              <button className="new-report-button" onClick={onReset}>{t.startAgain}<ArrowRight size={16} /></button>
            </>
          )}
        </>
      )}
      <div className="voice-disclaimer"><DemoTag>{t.demoLabel}</DemoTag><span>{t.audioDisclaimer}</span></div>

      {demoOpen && (
        <div className="demo-drawer-backdrop" onClick={(event) => event.target === event.currentTarget && setDemoOpen(false)}>
          <section className="demo-drawer" role="dialog" aria-modal="true" aria-labelledby="demo-script-title">
            <div className="drawer-handle" />
            <div className="demo-drawer-header">
              <div><h2 id="demo-script-title">{t.demoScriptTitle}</h2><p>{t.demoScriptHint}</p></div>
              <button className="icon-button drawer-close" onClick={() => setDemoOpen(false)} aria-label={t.demoScriptClose}><X size={18} /></button>
            </div>
            <div className="demo-script-list">
              {demoScripts.map((script) => (
                <button key={script.lang} className="demo-script-option" onClick={() => { setDemoOpen(false); submit(script.text, script.lang); }}>
                  <span className={`script-language script-${script.lang}`}>{script.label}</span>
                  <span className="script-text">{script.text}</span>
                  <ArrowRight size={16} />
                </button>
              ))}
            </div>
          </section>
        </div>
      )}
    </main>
  );
}

function TimelineStep({ item, status, isLast }) {
  const { t } = useLanguage();
  const labels = { freeze: t.freeze, revoke: t.revoke, trace: t.trace, classify: t.classify, dossier: t.dossier };
  const statuses = { pending: t.pending, running: t.running, done: t.done };
  return (
    <div className={`timeline-step step-${status}`}>
      <div className="timeline-rail"><div className="timeline-node">{status === "done" ? <Check size={13} /> : item.icon}</div>{!isLast && <div className="timeline-line" />}</div>
      <div className="timeline-step-copy"><strong>{labels[item.id]}</strong><span>{status === "done" ? `✓ ${statuses.done}` : statuses[status]}</span></div>
      {status === "running" && <span className="step-spinner" />}
    </div>
  );
}

const routes = {
  home: "/",
  voice: "/emergency",
  scan: "/scan",
  dossier: "/dossier",
  send: "/send-money",
  soundbox: "/soundbox",
  privacy: "/privacy",
};

function screenFromPath(pathname) {
  return Object.entries(routes).find(([, path]) => path === pathname)?.[0] || "home";
}

function Toast({ toast, onDismiss }) {
  const { t } = useLanguage();
  useEffect(() => {
    if (!toast) return undefined;
    const timer = window.setTimeout(onDismiss, 4200);
    return () => window.clearTimeout(timer);
  }, [toast, onDismiss]);
  if (!toast) return null;
  return (
    <div className={`app-toast toast-${toast.kind}`} role={toast.kind === "error" ? "alert" : "status"} aria-live="polite">
      <span>{toast.message}</span>
      <button onClick={onDismiss} aria-label={t.dismissToast}><X size={15} /></button>
    </div>
  );
}

export default function App() {
  const { t } = useLanguage();
  const [screen, setScreen] = useState(() => screenFromPath(window.location.pathname));
  const [user, setUser] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [session, setSession] = useState(null);
  const [startedAt, setStartedAt] = useState(0);
  const [initialMessage, setInitialMessage] = useState("");
  const [dossierMeta, setDossierMeta] = useState(null);
  const [dossierData, setDossierData] = useState(null);
  const [dossierLoading, setDossierLoading] = useState(false);
  const [dossierError, setDossierError] = useState("");
  const [dossierConfirmed, setDossierConfirmed] = useState(false);
  const [dossierConfirming, setDossierConfirming] = useState(false);
  const [submission, setSubmission] = useState(null);
  const [toast, setToast] = useState(null);
  const [online, setOnline] = useState(() => navigator.onLine);
  const [resetKey, setResetKey] = useState(0);

  const showToast = useCallback((message, kind = "error") => {
    setToast({ id: Date.now(), message, kind });
  }, []);
  const dismissToast = useCallback(() => setToast(null), []);
  const navigate = useCallback((nextScreen, replace = false) => {
    const path = routes[nextScreen] || "/";
    window.history[replace ? "replaceState" : "pushState"]({ screen: nextScreen }, "", path);
    setScreen(nextScreen);
  }, []);

  const refreshHomeData = useCallback(async () => {
    setLoading(true);
    try {
      const [userData, transactionData, metricsData] = await Promise.all([
        api.getUser(), api.getTransactions(5), api.getMetrics(),
      ]);
      setUser(userData);
      setTransactions(transactionData);
      setMetrics(metricsData);
      return true;
    } catch {
      showToast(t.loadError, "error");
      return false;
    } finally {
      setLoading(false);
    }
  }, [showToast, t.loadError]);

  useEffect(() => { refreshHomeData(); }, [refreshHomeData]);
  useEffect(() => {
    const onPopState = () => setScreen(screenFromPath(window.location.pathname));
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    window.addEventListener("popstate", onPopState);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("popstate", onPopState);
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const startEmergency = (message = "") => {
    setSession(globalThis.crypto?.randomUUID?.() || `demo-${Date.now()}`);
    setStartedAt(Date.now());
    setInitialMessage(message);
    setSubmission(null);
    navigate("voice");
  };

  const finishVoiceFlow = async (meta) => {
    setDossierMeta({ ...meta, transaction: transactions[0], transactions });
    setDossierData(null);
    setDossierError("");
    setDossierLoading(true);
    setDossierConfirmed(false);
    setSubmission(null);
    navigate("dossier");
    try {
      const dossier = await api.createDossier(meta.sessionId);
      setDossierData(dossier);
    } catch {
      setDossierError(t.dossierLoadError);
      showToast(t.dossierLoadError, "error");
    } finally {
      setDossierLoading(false);
    }
  };

  const selectDossierTransaction = async (utr) => {
    if (!dossierMeta?.sessionId) return false;
    setDossierLoading(true);
    setDossierError("");
    try {
      const updated = await api.selectDossierTransaction(dossierMeta.sessionId, utr);
      setDossierData(updated);
      const selected = transactions.find((transaction) => transaction.utr === utr);
      if (selected) {
        setDossierMeta((current) => ({ ...current, transaction: selected }));
      }
      setDossierConfirmed(false);
      setSubmission(null);
      showToast(t.transactionUpdated, "success");
      return true;
    } catch {
      setDossierError(t.transactionUpdateError);
      showToast(t.transactionUpdateError, "error");
      return false;
    } finally {
      setDossierLoading(false);
    }
  };

  const confirmDossierDetails = async (utr) => {
    if (!dossierMeta?.sessionId) return false;
    setDossierConfirming(true);
    setDossierError("");
    try {
      const result = await api.confirmDossier(dossierMeta.sessionId, utr);
      setDossierConfirmed(Boolean(result.confirmed));
      if (result.confirmed) showToast(t.detailsConfirmationSaved, "success");
      return Boolean(result.confirmed);
    } catch {
      setDossierError(t.detailsConfirmationError);
      showToast(t.detailsConfirmationError, "error");
      return false;
    } finally {
      setDossierConfirming(false);
    }
  };

  const submitDossier = () => {
    if (!dossierConfirmed) return;
    const reference = `MOCK-UDIR-${new Date().getFullYear()}-${String(Date.now()).slice(-6)}`;
    setSubmission({ reference });
    showToast(t.submissionSimulated, "success");
  };

  const resetDemo = async () => {
    window.speechSynthesis?.cancel();
    setInitialMessage("");
    setSession(null);
    setStartedAt(0);
    setDossierMeta(null);
    setDossierData(null);
    setDossierError("");
    setDossierConfirmed(false);
    setDossierConfirming(false);
    setSubmission(null);
    setResetKey((value) => value + 1);
    setToast(null);
    navigate("home");
    // Reset this frontend's demo/session state and reload its fixtures; no reset endpoint is in the shared contract.
    const refreshed = await refreshHomeData();
    if (refreshed) showToast(t.resetDone, "success");
  };

  return (
    <div className="app-backdrop">
      <div className="phone-shell">
        {!online && <div className="offline-banner"><WifiOff size={14} />{t.offlineBanner}</div>}
        {screen === "home" && (
          <HomeScreen
            user={user} transactions={transactions} metrics={metrics} loading={loading}
            onEmergency={() => startEmergency()}
            onScan={() => navigate("scan")}
            onSendMoney={() => navigate("send")}
            onSoundbox={() => navigate("soundbox")}
            onPrivacy={() => navigate("privacy")}
            onReset={resetDemo}
          />
        )}
        {screen === "voice" && (
          <VoiceScreen
            key={session}
            sessionId={session}
            startedAt={startedAt}
            initialMessage={initialMessage}
            onBack={() => navigate("home")}
            onReset={() => startEmergency()}
            onFlowDone={finishVoiceFlow}
          />
        )}
        {screen === "dossier" && (
          <DossierScreen
            data={dossierData}
            loading={dossierLoading}
            error={dossierError}
            summary={dossierMeta}
            submission={submission}
            detailsConfirmed={dossierConfirmed}
            confirming={dossierConfirming}
            onConfirmDetails={confirmDossierDetails}
            onWrongTransaction={selectDossierTransaction}
            onBack={() => navigate("home")}
            onSubmit={submitDossier}
          />
        )}
        {screen === "scan" && (
          <Suspense fallback={<main className="feature-screen"><p>{t.loading}</p></main>}>
            <ScanScreen onBack={() => navigate("home")} />
          </Suspense>
        )}
        {screen === "send" && <SendMoneyScreen onBack={() => navigate("home")} onToast={showToast} />}
        {screen === "soundbox" && (
          <SoundboxScreen
            key={resetKey}
            onBack={() => navigate("home")}
            onHelp={(phrase) => startEmergency(phrase)}
            onToast={showToast}
          />
        )}
        {screen === "privacy" && <PrivacyScreen onBack={() => navigate("home")} onReset={resetDemo} />}
        <Toast toast={toast} onDismiss={dismissToast} />
      </div>
      <div className="desktop-footnote"><ShieldCheck size={14} /> RakShak AI · {t.demoLabel}</div>
    </div>
  );
}
