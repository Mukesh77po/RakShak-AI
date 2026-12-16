import { useState } from "react";
import {
  ArrowLeft, Check, CheckCircle2, Download, FileJson2, FileText, ShieldAlert,
} from "lucide-react";
import { useLanguage } from "../context/LanguageContext.jsx";

const money = (value) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(Number(value) || 0);

const readableKey = (key) => String(key)
  .replaceAll("_", " ")
  .replace(/\b\w/g, (letter) => letter.toUpperCase());

function makeMockPdf(summary, udir, cyber) {
  const ascii = (value) => String(value ?? "").replace(/[^\x20-\x7E]/g, "?").replace(/[()\\]/g, "\\$&");
  const lines = [
    "RAKSHAK AI - MOCK DISPUTE DOSSIER",
    "PROTOTYPE ONLY - SUBMISSION IS SIMULATED",
    `Fraud type: ${summary.fraudLabel}`,
    `Amount: ${money(summary.amount)}`,
    `UTR: ${summary.utr}`,
    `Beneficiary VPA: ${summary.vpa}`,
    `Time: ${summary.time}`,
    "",
    "NPCI UDIR payload:",
    ...Object.entries(udir || {}).map(([key, value]) => `${readableKey(key)}: ${typeof value === "object" ? JSON.stringify(value) : value}`),
    "",
    "1930 / I4C cyber report:",
    ...Object.entries(cyber || {}).map(([key, value]) => `${readableKey(key)}: ${typeof value === "object" ? JSON.stringify(value) : value}`),
  ].map(ascii);
  const stream = `BT\n/F1 13 Tf\n50 790 Td\n(${lines[0]}) Tj\n/F1 9 Tf\n0 -20 Td\n(${lines[1]}) Tj\n${lines.slice(2).map((line) => `0 -16 Td\n(${line}) Tj`).join("\n")}\nET`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /Length ${new TextEncoder().encode(stream).length} >>\nstream\n${stream}\nendstream`,
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = [0];
  objects.forEach((object, index) => {
    offsets.push(new TextEncoder().encode(pdf).length);
    pdf += `${index + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xrefOffset = new TextEncoder().encode(pdf).length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  pdf += offsets.slice(1).map((offset) => `${String(offset).padStart(10, "0")} 00000 n \n`).join("");
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF`;
  return new Blob([pdf], { type: "application/pdf" });
}

function FieldRows({ value }) {
  const entries = Object.entries(value || {});
  if (!entries.length) return <p className="empty-payload">—</p>;
  return (
    <dl className="payload-fields">
      {entries.map(([key, fieldValue]) => {
        const nested = fieldValue && typeof fieldValue === "object";
        return (
          <div className={`payload-field ${nested ? "payload-field-nested" : ""}`} key={key}>
            <dt>{readableKey(key)}</dt>
            <dd>
              {Array.isArray(fieldValue)
                ? fieldValue.join(", ")
                : nested
                  ? <FieldRows value={fieldValue} />
                  : String(fieldValue ?? "—")}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

function DossierSkeleton() {
  return (
    <div className="dossier-skeleton" aria-label="Loading dispute dossier">
      <div className="skeleton-block skeleton-summary" />
      <div className="skeleton-block skeleton-tabs" />
      <div className="skeleton-block skeleton-payload" />
      <div className="skeleton-block skeleton-button" />
    </div>
  );
}

export default function DossierScreen({
  data, loading, error, summary: sourceSummary, submission, onBack, onSubmit,
}) {
  const { lang, t } = useLanguage();
  const [activeTab, setActiveTab] = useState("udir");
  const [showRaw, setShowRaw] = useState(false);
  const payload = data?.udir_payload || {};
  const cyber = data?.cyber_report || {};
  const fraudType = sourceSummary?.fraudType || payload.fraud_type || "fake_qr_collect";
  const fraudLabel = t[`fraud_${fraudType}`] || readableKey(fraudType);
  const timestamp = payload.ts || sourceSummary?.transaction?.ts || new Date().toISOString();
  const summary = {
    fraudLabel,
    amount: payload.amount ?? sourceSummary?.transaction?.amount ?? 15000,
    utr: payload.utr || sourceSummary?.transaction?.utr || "DEMO-UTR-001",
    vpa: payload.payee_vpa || sourceSummary?.transaction?.payee_vpa || "unknown-demo@upi",
    time: new Date(timestamp).toLocaleString({ en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" }[lang] || "en-IN"),
  };
  const shownPayload = activeTab === "udir" ? payload : cyber;
  const json = JSON.stringify(shownPayload, null, 2);

  const handleDownload = (event) => {
    const pdfUrl = data?.pdf_url || "";
    if (pdfUrl && !pdfUrl.startsWith("#") && !pdfUrl.startsWith("mock:")) return;
    event.preventDefault();
    const blobUrl = URL.createObjectURL(makeMockPdf(summary, payload, cyber));
    const anchor = document.createElement("a");
    anchor.href = blobUrl;
    anchor.download = `rakshak-mock-dossier-${summary.utr}.pdf`;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
  };

  return (
    <main className="feature-screen dossier-screen">
      <header className="feature-header">
        <button className="icon-button back-button" onClick={onBack} aria-label={t.back}><ArrowLeft size={19} /></button>
        <div><strong>{t.dossierTitle}</strong><span>{t.dossierSubtitle}</span></div>
        <span className="prototype-mini">{t.mockLabel}</span>
      </header>

      <div className="prototype-warning"><ShieldAlert size={15} /><span>{t.submissionSimulated}</span></div>
      {loading ? <DossierSkeleton /> : (
        <>
          <section className="dossier-summary-card">
            <div className="dossier-summary-top">
              <div><span className="eyebrow">{t.incidentType}</span><h1>{summary.fraudLabel}</h1></div>
              <span className={`severity-chip severity-${(sourceSummary?.severity || "high").toLowerCase()}`}>
                {t.severityLabel}: {t[`severity_${(sourceSummary?.severity || "high").toLowerCase()}`] || sourceSummary?.severity || "—"}
              </span>
            </div>
            <div className="dossier-amount">{money(summary.amount)}<span>{t.amount}</span></div>
            <div className="dossier-summary-grid">
              <SummaryDatum label={t.utr} value={summary.utr} />
              <SummaryDatum label={t.beneficiaryVpa} value={summary.vpa} />
              <SummaryDatum label={t.transactionTime} value={summary.time} wide />
            </div>
          </section>

          {error && <div className="dossier-error"><ShieldAlert size={15} />{error}</div>}
          <section className="payload-card">
            <div className="payload-tabs" role="tablist" aria-label={t.dossierTabs}>
              <button role="tab" aria-selected={activeTab === "udir"} className={activeTab === "udir" ? "payload-tab active" : "payload-tab"} onClick={() => { setActiveTab("udir"); setShowRaw(false); }}>
                <FileJson2 size={15} />{t.udirTab}
              </button>
              <button role="tab" aria-selected={activeTab === "cyber"} className={activeTab === "cyber" ? "payload-tab active" : "payload-tab"} onClick={() => { setActiveTab("cyber"); setShowRaw(false); }}>
                <FileText size={15} />{t.cyberTab}
              </button>
            </div>
            <div className="payload-heading">
              <div><strong>{activeTab === "udir" ? t.udirPayloadTitle : t.cyberPayloadTitle}</strong><span>{t.redactedMetadataOnly}</span></div>
              <button className="raw-toggle" onClick={() => setShowRaw((value) => !value)}><FileJson2 size={13} />{showRaw ? t.readableFields : t.viewRawJson}</button>
            </div>
            {showRaw
              ? <pre className="raw-json"><code>{json}</code></pre>
              : <FieldRows value={shownPayload} />}
          </section>

          <a className="download-pdf-button" href={data?.pdf_url || "#mock-dossier"} download onClick={handleDownload}>
            <Download size={17} />{t.downloadPdf}<span>{t.mockLabel}</span>
          </a>

          {submission ? (
            <section className="submission-success" role="status">
              <CheckCircle2 size={24} />
              <div><strong>{t.submissionSuccess}</strong><span>{t.mockReference}: <b>{submission.reference}</b></span></div>
            </section>
          ) : (
            <button className="submit-dossier-button" onClick={onSubmit} disabled={loading}>
              <Check size={19} />{t.submitOneTap}
            </button>
          )}
          <p className="submission-note">{t.submissionNotSent}</p>
        </>
      )}
      <button className="reset-inline-link" onClick={onBack}>{t.home}</button>
    </main>
  );
}

function SummaryDatum({ label, value, wide = false }) {
  return <div className={`summary-datum ${wide ? "summary-datum-wide" : ""}`}><span>{label}</span><strong>{value}</strong></div>;
}
