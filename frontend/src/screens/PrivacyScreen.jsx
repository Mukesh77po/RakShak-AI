import { ArrowLeft, AudioLines, CheckCircle2, Database, FileText, LockKeyhole, RotateCcw, ShieldCheck } from "lucide-react";
import { useLanguage } from "../context/LanguageContext.jsx";

export default function PrivacyScreen({ onBack, onReset }) {
  const { t } = useLanguage();
  const items = [
    { icon: <AudioLines size={17} />, title: t.privacyAudioTitle, text: t.privacyAudioText, state: t.neverSaved },
    { icon: <FileText size={17} />, title: t.privacyTranscriptTitle, text: t.privacyTranscriptText, state: t.sessionMemoryOnly },
    { icon: <Database size={17} />, title: t.privacyMetadataTitle, text: t.privacyMetadataText, state: t.redactedOnly },
    { icon: <LockKeyhole size={17} />, title: t.privacyConsentTitle, text: t.privacyConsentText, state: t.explicitConsent },
  ];

  return (
    <main className="feature-screen privacy-screen">
      <header className="feature-header">
        <button className="icon-button back-button" onClick={onBack} aria-label={t.back}><ArrowLeft size={19} /></button>
        <div><strong>{t.privacyPanelTitle}</strong><span>{t.privacyPanelSubtitle}</span></div>
        <span className="prototype-mini">{t.prototype}</span>
      </header>
      <section className="privacy-hero">
        <div className="privacy-hero-icon"><ShieldCheck size={26} /></div>
        <span className="privacy-hero-eyebrow">{t.privacyByDesign}</span>
        <h1>{t.whatRakshakStores}</h1>
        <p>{t.privacyIntro}</p>
      </section>
      <section className="privacy-storage-list">
        {items.map((item) => (
          <article className="privacy-storage-item" key={item.title}>
            <span className="privacy-item-icon">{item.icon}</span>
            <div className="privacy-item-copy"><strong>{item.title}</strong><p>{item.text}</p><span><CheckCircle2 size={12} />{item.state}</span></div>
          </article>
        ))}
      </section>
      <div className="privacy-mock-disclaimer">{t.privacyMockDisclaimer}</div>
      <button className="reset-demo-button" onClick={onReset}><RotateCcw size={16} />{t.resetDemo}</button>
      <button className="reset-inline-link" onClick={onBack}>{t.back}</button>
    </main>
  );
}
