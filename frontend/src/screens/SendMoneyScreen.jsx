import { useEffect, useState } from "react";
import {
  ArrowLeft, ArrowRight, Banknote, Check, PhoneCall, ShieldAlert, X,
} from "lucide-react";
import { useLanguage } from "../context/LanguageContext.jsx";
import { languages } from "../i18n.js";
import * as api from "../api/index.js";

const money = (value) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(Number(value) || 0);

function warningLanguage(code) {
  return languages.find((item) => item.code === code)?.speech || "en-IN";
}

function WarningModal({ amount, vpa, onCall, warnText, reasons = [], onKnowThem, onCancel }) {
  const { lang, t } = useLanguage();
  const amountLabel = money(amount);
  const warning = warnText || (onCall ? t.warnCallPayment : t.warnUnverifiedPayment)
    .replace("{amount}", amountLabel)
    .replace("{vpa}", vpa);

  useEffect(() => {
    if (!window.speechSynthesis || typeof window.SpeechSynthesisUtterance !== "function") return undefined;
    window.speechSynthesis.cancel();
    const utterance = new window.SpeechSynthesisUtterance(warning);
    utterance.lang = warningLanguage(lang);
    const prefix = utterance.lang.split("-")[0].toLowerCase();
    const voices = window.speechSynthesis.getVoices();
    utterance.voice = voices.find((voice) => voice.lang.toLowerCase() === utterance.lang.toLowerCase())
      || voices.find((voice) => voice.lang.toLowerCase().startsWith(`${prefix}-`))
      || null;
    window.speechSynthesis.speak(utterance);
    return () => window.speechSynthesis.cancel();
  }, [lang, warning]);

  return (
    <div className="risk-warning-backdrop" role="presentation">
      <section className="risk-warning-modal" role="alertdialog" aria-modal="true" aria-labelledby="risk-warning-title">
        <div className="risk-alert-icon"><ShieldAlert size={27} /></div>
        <span className="risk-prototype-tag">{t.mockRiskFixture}</span>
        <h1 id="risk-warning-title">{t.pauseAndCheck}</h1>
        <p className="risk-warning-copy">{warning}</p>
        {reasons.length > 0 && (
          <div className="warning-reasons">
            <strong>{t.whyThisWarning}</strong>
            {reasons.map((reason) => (
              <span key={reason}>{t[`riskReason_${reason}`] || reason.replaceAll("_", " ")}</span>
            ))}
          </div>
        )}
        <div className="risk-transfer-preview">
          <span>{t.toRecipient}</span><strong>{vpa}</strong>
          <span>{t.amount}</span><strong>{amountLabel}</strong>
          {onCall && <span className="call-warning-row"><PhoneCall size={13} />{t.activeCallWarning}</span>}
        </div>
        <p className="risk-advice">{t.verifyBeforePay}</p>
        <div className="risk-warning-actions">
          <button className="risk-cancel-button" onClick={onCancel}><X size={16} />{t.cancelPayment}</button>
          <button className="risk-continue-button" onClick={onKnowThem}>{t.iKnowThem}<ArrowRight size={16} /></button>
        </div>
      </section>
    </div>
  );
}

export default function SendMoneyScreen({ onBack, onToast }) {
  const { lang, t } = useLanguage();
  const [payeeVpa, setPayeeVpa] = useState("");
  const [amount, setAmount] = useState("12000");
  const [onCall, setOnCall] = useState(true);
  const [urgencyText, setUrgencyText] = useState("");
  const [checking, setChecking] = useState(false);
  const [riskResult, setRiskResult] = useState(null);
  const [warningOpen, setWarningOpen] = useState(false);
  const [acknowledgedRisk, setAcknowledgedRisk] = useState(false);
  const [paymentComplete, setPaymentComplete] = useState(false);
  const [error, setError] = useState("");

  const resetRiskDecision = () => {
    setRiskResult(null);
    setAcknowledgedRisk(false);
    setWarningOpen(false);
  };

  const checkRisk = async () => {
    const numericAmount = Number(amount);
    if (!payeeVpa.trim() || !Number.isFinite(numericAmount) || numericAmount <= 0) {
      setError(t.enterValidPayment);
      return;
    }
    setError("");
    setChecking(true);
    setRiskResult(null);
    setAcknowledgedRisk(false);
    try {
      // Request follows the shared contract exactly; UI locale stays client-side.
      const result = await api.precheck({
        payee_vpa: payeeVpa.trim(),
        amount: numericAmount,
        on_call: onCall,
        urgency_text: urgencyText.trim() || undefined,
        lang,
      });
      setRiskResult(result);
      if (String(result.risk).toLowerCase() === "high") {
        setWarningOpen(true);
      } else {
        setAcknowledgedRisk(true);
      }
    } catch {
      setError(t.precheckError);
      onToast(t.precheckError, "error");
    } finally {
      setChecking(false);
    }
  };

  const confirmDemoPayment = () => {
    setPaymentComplete(true);
    onToast(t.paymentSimulated, "success");
  };

  return (
    <main className="feature-screen send-money-screen">
      <header className="feature-header">
        <button className="icon-button back-button" onClick={onBack} aria-label={t.back}><ArrowLeft size={19} /></button>
        <div><strong>{t.sendMoneyTitle}</strong><span>{t.precheckSubtitle}</span></div>
        <span className="prototype-mini">{t.mockLabel}</span>
      </header>

      <section className="send-money-card">
        <div className="send-money-icon"><Banknote size={22} /></div>
        <h1>{t.sendMoneyTitle}</h1>
        <p>{t.precheckIntro}</p>
        <label className="form-label" htmlFor="recipient-vpa">{t.recipientVpa}</label>
        <input
          id="recipient-vpa"
          className="form-input"
          value={payeeVpa}
          onChange={(event) => { setPayeeVpa(event.target.value); setPaymentComplete(false); resetRiskDecision(); }}
          placeholder="name@bank"
          autoComplete="off"
          inputMode="email"
        />
        <label className="form-label" htmlFor="payment-amount">{t.amount}</label>
        <div className="amount-input-wrap"><span>₹</span><input id="payment-amount" className="form-input" type="number" min="1" step="1" value={amount} onChange={(event) => { setAmount(event.target.value); setPaymentComplete(false); resetRiskDecision(); }} /></div>
        <label className="form-label" htmlFor="urgency-text">{t.urgencyTextLabel}</label>
        <textarea
          id="urgency-text"
          className="form-input urgency-text-input"
          value={urgencyText}
          maxLength={500}
          onChange={(event) => { setUrgencyText(event.target.value); resetRiskDecision(); }}
          placeholder={t.urgencyTextPlaceholder}
          rows={2}
        />
        <label className="call-toggle-row" htmlFor="on-call-toggle">
          <span className="call-toggle-icon"><PhoneCall size={16} /></span>
          <span className="call-toggle-copy"><strong>{t.onCallLabel}</strong><small>{t.onCallHint}</small></span>
          <input id="on-call-toggle" type="checkbox" checked={onCall} onChange={(event) => { setOnCall(event.target.checked); resetRiskDecision(); }} />
          <span className="toggle-track" aria-hidden="true"><span /></span>
        </label>
        {error && <p className="inline-error">{error}</p>}
        {riskResult && (
          <div className={`risk-result-panel risk-${String(riskResult.risk).toLowerCase()}`}>
            <div className="risk-result-strip"><ShieldAlert size={15} /><span>{t.riskResultLabel}: <strong>{t[`risk_${String(riskResult.risk).toLowerCase()}`] || riskResult.risk}</strong> · {t.mockRiskFixture}</span></div>
            {riskResult.reasons?.length > 0 && (
              <div className="risk-reasons">
                <strong>{t.whyThisWarning}</strong>
                <ul>{riskResult.reasons.map((reason) => (
                  <li key={reason}>{t[`riskReason_${reason}`] || reason.replaceAll("_", " ")}</li>
                ))}</ul>
              </div>
            )}
          </div>
        )}
        <button className="precheck-button" onClick={checkRisk} disabled={checking || paymentComplete}>
          {checking ? <span className="button-spinner" /> : <ShieldAlert size={17} />}
          {checking ? t.checkingPayment : t.checkBeforePay}
        </button>
        {acknowledgedRisk && !paymentComplete && (
          <button className="confirm-demo-payment" onClick={confirmDemoPayment}><Check size={17} />{t.confirmDemoPayment}</button>
        )}
        {paymentComplete && <div className="payment-simulated-note"><Check size={15} />{t.paymentSimulated}</div>}
        <p className="mock-payment-note">{t.noRealPaymentSent}</p>
      </section>
      <div className="voice-disclaimer"><span className="demo-tag"><span className="demo-dot" />{t.mockLabel}</span></div>

      {warningOpen && (
        <WarningModal
          amount={amount}
          vpa={payeeVpa}
          onCall={onCall}
          warnText={riskResult?.warn_text}
          reasons={riskResult?.reasons || []}
          onKnowThem={() => { setWarningOpen(false); setAcknowledgedRisk(true); }}
          onCancel={() => { setWarningOpen(false); setAcknowledgedRisk(false); onToast(t.paymentCancelled, "info"); }}
        />
      )}
    </main>
  );
}
