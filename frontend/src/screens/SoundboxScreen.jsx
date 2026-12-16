import { useEffect, useState } from "react";
import {
  ArrowLeft, BellRing, Check, CircleHelp, Mic, Play, ShieldCheck, Volume2,
} from "lucide-react";
import { useLanguage } from "../context/LanguageContext.jsx";
import { languages } from "../i18n.js";

const initialPayments = [
  { id: "pay-demo-1", name: "Asha", amount: 620, time: "10:42 AM" },
  { id: "pay-demo-2", name: "Ravi", amount: 185, time: "10:18 AM" },
  { id: "pay-demo-3", name: "Lakshmi", amount: 2400, time: "09:56 AM" },
];

const money = (value) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(Number(value) || 0);

const speechCodeFor = (lang) => languages.find((item) => item.code === lang)?.speech || "en-IN";

export default function SoundboxScreen({ onBack, onHelp, onToast }) {
  const { lang, setLang, t } = useLanguage();
  const [payments, setPayments] = useState(initialPayments);
  const [lastPayment, setLastPayment] = useState(initialPayments[0]);
  const [isSpeaking, setIsSpeaking] = useState(false);

  useEffect(() => () => window.speechSynthesis?.cancel(), []);

  const speak = (payment) => {
    if (!window.speechSynthesis || typeof window.SpeechSynthesisUtterance !== "function") {
      onToast(t.soundboxVoiceUnavailable, "info");
      return;
    }
    const utterance = new window.SpeechSynthesisUtterance(
      t.soundboxSpoken.replace("{amount}", money(payment.amount)).replace("{name}", payment.name),
    );
    utterance.lang = speechCodeFor(lang);
    const prefix = utterance.lang.split("-")[0].toLowerCase();
    const voices = window.speechSynthesis.getVoices();
    utterance.voice = voices.find((voice) => voice.lang.toLowerCase() === utterance.lang.toLowerCase())
      || voices.find((voice) => voice.lang.toLowerCase().startsWith(`${prefix}-`))
      || null;
    utterance.onstart = () => setIsSpeaking(true);
    utterance.onend = () => setIsSpeaking(false);
    utterance.onerror = () => setIsSpeaking(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  };

  const simulatePayment = () => {
    const payment = {
      id: `pay-demo-${Date.now()}`,
      name: ["Meena", "Arjun", "Kiran"][payments.length % 3],
      amount: [320, 780, 1250][payments.length % 3],
      time: new Date().toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }),
    };
    setLastPayment(payment);
    setPayments((previous) => [payment, ...previous].slice(0, 5));
    speak(payment);
    onToast(t.soundboxPaymentSimulated, "success");
  };

  const reportDoubleDebit = () => {
    window.speechSynthesis?.cancel();
    setIsSpeaking(false);
    onHelp(t.doubleDebitPhrase);
  };

  return (
    <main className="feature-screen soundbox-page">
      <header className="feature-header">
        <button className="icon-button back-button" onClick={onBack} aria-label={t.back}><ArrowLeft size={19} /></button>
        <div><strong>{t.soundboxTitle}</strong><span>{t.soundboxMerchant}</span></div>
        <label className="feature-language-select"><span className="sr-only">{t.language}</span><select aria-label={t.language} value={lang} onChange={(event) => setLang(event.target.value)}>{languages.map((item) => <option key={item.code} value={item.code}>{item.native}</option>)}</select></label>
      </header>

      <section className="soundbox-device">
        <div className="device-topline"><span className="device-brand"><ShieldCheck size={15} />RakShak Soundbox</span><span className="device-online"><i />{t.deviceOnline}</span></div>
        <div className={`device-display ${isSpeaking ? "device-display-speaking" : ""}`}>
          <span>{t.lastPayment}</span>
          <strong>{money(lastPayment.amount)}</strong>
          <div className="device-payment-status"><Check size={14} />{t.paymentReceived}</div>
        </div>
        <div className="device-speaker" aria-label={t.soundboxSpeaker}>
          {Array.from({ length: 21 }, (_, index) => <i key={index} />)}
        </div>
        <div className="device-bottomline"><span>UPI · MOCK PSP</span><span>{t.audioAlert}</span><Volume2 size={15} /></div>
        <button className={`device-help-button ${isSpeaking ? "device-help-active" : ""}`} onClick={reportDoubleDebit} aria-label={t.soundboxHelp}>
          <CircleHelp size={21} /><span>{t.soundboxHelp}</span>
        </button>
        <p className="device-help-caption">{t.doubleDebitHint}</p>
      </section>

      <div className="soundbox-actions">
        <button className="simulate-payment-button" onClick={simulatePayment}><BellRing size={17} />{t.simulateIncoming}</button>
        <button className="double-debit-button" onClick={reportDoubleDebit}><Mic size={16} />{t.reportDoubleDebit}</button>
      </div>

      <section className="soundbox-history">
        <div className="section-heading"><h2>{t.incomingPayments}</h2><span className="history-count">{payments.length} {t.demoItems}</span></div>
        <div className="transaction-list">
          {payments.map((payment) => (
            <div className="transaction-row" key={payment.id}>
              <div className="transaction-icon transaction-icon-1"><Check size={17} /></div>
              <div className="transaction-main"><strong>{t.fromCustomer.replace("{name}", payment.name)}</strong><span>{payment.time} · {t.mockLabel}</span></div>
              <div className="transaction-amount"><strong className="amount-in">+{money(payment.amount)}</strong><span>{t.received}</span></div>
            </div>
          ))}
        </div>
      </section>

      <button className="soundbox-replay" onClick={() => speak(lastPayment)}><Play size={14} />{t.replayVoiceAlert}</button>
      <div className="soundbox-demo-note"><span className="demo-tag"><span className="demo-dot" />{t.mockLabel}</span><p>{t.noRealPaymentSent}</p></div>
    </main>
  );
}
