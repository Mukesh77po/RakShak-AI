import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft, Camera, Check, CreditCard, QrCode, ShieldAlert, Upload, X,
} from "lucide-react";
import { BrowserQRCodeReader } from "@zxing/browser";
import { QRCodeSVG } from "qrcode.react";
import { useLanguage } from "../context/LanguageContext.jsx";
import * as api from "../api/index.js";
import {
  findActiveMandateForPayee,
  isMockFlaggedUpiVpa,
  parseUpiPaymentQr,
} from "../upi.js";

const money = (value) => new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
}).format(Number(value) || 0);

const makeUpiQr = (payeeVpa, payeeName, amount) => (
  `upi://pay?pa=${encodeURIComponent(payeeVpa)}&pn=${encodeURIComponent(payeeName)}&am=${amount}&cu=INR`
);

const SAMPLE_PAYMENTS = [
  {
    id: "flagged",
    titleKey: "scanSampleScam",
    noteKey: "scanSampleScamNote",
    tagKey: "scanSampleFlaggedTag",
    payload: makeUpiQr("collect-fast@okscam", "Unknown QR Merchant", 15000),
    tone: "scan-sample-flagged",
  },
  {
    id: "normal",
    titleKey: "scanSampleNormal",
    noteKey: "scanSampleNormalNote",
    tagKey: "scanSampleNormalTag",
    payload: makeUpiQr("freshmart@okhdfcbank", "FreshMart Store", 2400),
    tone: "scan-sample-normal",
  },
  {
    id: "autopay",
    titleKey: "scanSampleAutopay",
    noteKey: "scanSampleAutopayNote",
    tagKey: "scanSampleAutopayTag",
    payload: makeUpiQr("electricity@okhdfcbank", "Electricity Board", 1800),
    tone: "scan-sample-autopay",
  },
];

export default function ScanScreen({ onBack }) {
  const { t } = useLanguage();
  const videoRef = useRef(null);
  const controlsRef = useRef(null);
  const qrHandledRef = useRef(false);
  const scanSessionRef = useRef(0);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const [manualValue, setManualValue] = useState("");
  const [payment, setPayment] = useState(null);
  const [amount, setAmount] = useState("");
  const [mandates, setMandates] = useState([]);
  const [mandatesLoaded, setMandatesLoaded] = useState(false);
  const [mandatesError, setMandatesError] = useState(false);
  const [decision, setDecision] = useState("");
  const [imageLoading, setImageLoading] = useState(false);

  useEffect(() => {
    let active = true;
    api.getUser()
      .then((user) => {
        if (active) setMandates(Array.isArray(user?.mandates) ? user.mandates : []);
      })
      .catch(() => {
        if (active) setMandatesError(true);
      })
      .finally(() => {
        if (active) setMandatesLoaded(true);
      });
    return () => {
      active = false;
      scanSessionRef.current += 1;
      controlsRef.current?.stop();
      const stream = videoRef.current?.srcObject;
      stream?.getTracks?.().forEach((track) => track.stop());
    };
  }, []);

  const stopCamera = () => {
    scanSessionRef.current += 1;
    controlsRef.current?.stop();
    controlsRef.current = null;
    const stream = videoRef.current?.srcObject;
    stream?.getTracks?.().forEach((track) => track.stop());
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraActive(false);
  };

  const readQr = (rawValue) => {
    stopCamera();
    setCameraError("");
    setDecision("");
    try {
      const parsed = parseUpiPaymentQr(rawValue);
      setPayment(parsed);
      setAmount(parsed.amount == null ? "" : String(parsed.amount));
      setManualValue("");
    } catch (error) {
      setPayment(null);
      setCameraError(
        error.message === "unsupported_currency" ? t.scanCurrencyUnsupported : t.scanInvalidQr,
      );
    }
  };

  const uploadQrImage = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/") || file.size > 10 * 1024 * 1024) {
      setCameraError(t.scanImageInvalid);
      return;
    }

    const objectUrl = URL.createObjectURL(file);
    setImageLoading(true);
    setCameraError("");
    try {
      const result = await new BrowserQRCodeReader().decodeFromImageUrl(objectUrl);
      readQr(result.getText());
    } catch {
      setCameraError(t.scanImageNoQr);
    } finally {
      URL.revokeObjectURL(objectUrl);
      setImageLoading(false);
    }
  };

  const startCamera = async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError(t.scanCameraUnavailable);
      return;
    }
    if (!videoRef.current) return;
    const scanSession = ++scanSessionRef.current;
    qrHandledRef.current = false;
    setCameraError("");
    setCameraActive(true);
    try {
      const reader = new BrowserQRCodeReader();
      const controls = await reader.decodeFromVideoDevice(
        undefined,
        videoRef.current,
        (result, _error, scannerControls) => {
          if (
            !result
            || qrHandledRef.current
            || scanSession !== scanSessionRef.current
          ) return;
          qrHandledRef.current = true;
          scannerControls.stop();
          controlsRef.current = null;
          setCameraActive(false);
          readQr(result.getText());
        },
      );
      if (qrHandledRef.current || scanSession !== scanSessionRef.current) {
        controls.stop();
      } else {
        controlsRef.current = controls;
      }
    } catch {
      controlsRef.current?.stop();
      controlsRef.current = null;
      const stream = videoRef.current?.srcObject;
      stream?.getTracks?.().forEach((track) => track.stop());
      if (videoRef.current) videoRef.current.srcObject = null;
      setCameraActive(false);
      setCameraError(t.scanCameraDenied);
    }
  };

  const activeMandate = payment
    ? findActiveMandateForPayee(mandates, payment.payeeVpa)
    : null;
  const mockFlagged = payment ? isMockFlaggedUpiVpa(payment.payeeVpa) : false;
  const amountValue = Number(amount);
  const canConfirm = mandatesLoaded
    && !mandatesError
    && Number.isFinite(amountValue)
    && amountValue > 0
    && !decision;

  const confirmPayment = () => {
    if (!canConfirm) return;
    setDecision("paid");
  };

  const cancelPayment = () => {
    setDecision("cancelled");
  };

  const resetScan = () => {
    stopCamera();
    setPayment(null);
    setAmount("");
    setManualValue("");
    setCameraError("");
    setDecision("");
  };

  return (
    <main className="feature-screen scan-screen">
      <header className="feature-header">
        <button className="icon-button back-button" onClick={onBack} aria-label={t.back}>
          <ArrowLeft size={19} />
        </button>
        <div>
          <strong>{t.scanTitle}</strong>
          <span>{t.scanSubtitle}</span>
        </div>
        <span className="prototype-mini">{t.mockLabel}</span>
      </header>

      <section className="scan-card">
        <div className="scan-intro-icon"><QrCode size={22} /></div>
        <h1>{t.scanTitle}</h1>
        <p>{t.scanInstructions}</p>

        <div className={`camera-frame ${cameraActive ? "camera-frame-active" : ""}`}>
          <video ref={videoRef} className={cameraActive ? "camera-video" : "camera-video camera-video-hidden"} muted playsInline />
          {!cameraActive && (
            <div className="camera-placeholder">
              <Camera size={30} />
              <span>{t.scanCameraReady}</span>
            </div>
          )}
          {cameraActive && <span className="camera-live-tag"><i />{t.scanCameraLive}</span>}
        </div>
        <p className="scan-camera-privacy">{t.scanCameraPrivacy}</p>

        {cameraError && <p className="scan-error" role="alert">{cameraError}</p>}
        {mandatesError && <p className="scan-error" role="alert">{t.scanMandatesUnavailable}</p>}
        {!mandatesError && !mandatesLoaded && <p className="scan-muted">{t.scanCheckingMandates}</p>}

        <div className="scan-actions">
          {cameraActive ? (
            <button className="scan-primary-button scan-stop-button" type="button" onClick={stopCamera}>
              <X size={16} />{t.scanStopCamera}
            </button>
          ) : (
            <button className="scan-primary-button" type="button" onClick={startCamera} disabled={!mandatesLoaded || mandatesError}>
              <Camera size={16} />{t.scanStartCamera}
            </button>
          )}
          <label className={`scan-sample-button scan-upload-button ${imageLoading ? "scan-upload-disabled" : ""}`}>
            <Upload size={15} />{imageLoading ? t.scanReadingImage : t.scanUploadQr}
            <input
              className="scan-file-input"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              disabled={imageLoading}
              onChange={uploadQrImage}
            />
          </label>
        </div>

        {!payment && (
          <section className="scan-samples" aria-labelledby="scan-samples-title">
            <div className="scan-samples-heading">
              <h2 id="scan-samples-title">{t.scanSamplesTitle}</h2>
              <span>{t.mockLabel}</span>
            </div>
            <p>{t.scanSamplesDisclaimer}</p>
            <div className="scan-samples-grid">
              {SAMPLE_PAYMENTS.map((sample) => (
                <article
                  className={`scan-sample-card ${sample.tone}`}
                  key={sample.id}
                >
                  <QRCodeSVG value={sample.payload} size={116} level="M" title={t[sample.titleKey]} />
                  <span className="scan-sample-copy">
                    <strong>{t[sample.titleKey]}</strong>
                    <small>{t[sample.noteKey]}</small>
                    <em>{t[sample.tagKey]}</em>
                    <button type="button" onClick={() => readQr(sample.payload)}>{t.scanSelectSample}</button>
                  </span>
                </article>
              ))}
            </div>
          </section>
        )}

        {!payment && (
          <details className="scan-manual-entry">
            <summary>{t.scanManualEntry}</summary>
            <label className="form-label" htmlFor="upi-qr-content">{t.scanPasteLabel}</label>
            <textarea
              id="upi-qr-content"
              className="form-input"
              rows={2}
              value={manualValue}
              onChange={(event) => setManualValue(event.target.value)}
              placeholder="upi://pay?pa=merchant@bank&pn=Merchant&am=100"
            />
            <button
              className="scan-sample-button"
              type="button"
              disabled={!manualValue.trim()}
              onClick={() => readQr(manualValue)}
            >
              <QrCode size={15} />{t.scanReadLink}
            </button>
          </details>
        )}
      </section>

      {payment && (
        <section className="scan-review-card" aria-live="polite">
          <div className="scan-review-title">
            <span><CreditCard size={17} /></span>
            <div><strong>{t.scanReviewTitle}</strong><small>{t.scanQrParsed}</small></div>
          </div>
          <div className="scan-payment-details">
            <span>{t.recipientVpa}</span><strong>{payment.payeeName}</strong>
            <span>{t.beneficiaryVpa}</span><strong className="scan-vpa">{payment.payeeVpa}</strong>
          </div>
          <label className="form-label" htmlFor="scan-payment-amount">{t.amount}</label>
          <div className="amount-input-wrap">
            <span>₹</span>
            <input
              id="scan-payment-amount"
              className="form-input"
              type="number"
              min="0.01"
              step="0.01"
              value={amount}
              onChange={(event) => { setAmount(event.target.value); setDecision(""); }}
              placeholder="0.00"
              disabled={Boolean(decision)}
            />
          </div>

          {mandatesError ? (
            <div className="autopay-match-warning" role="alert">{t.scanMandatesUnavailable}</div>
          ) : !mandatesLoaded ? (
            <div className="autopay-no-match">{t.scanCheckingMandates}</div>
          ) : activeMandate ? (
            <div className="autopay-match-warning" role="alert">
              <div className="autopay-warning-heading"><ShieldAlert size={16} />{t.scanAutopayFound}</div>
              <p>
                {t.scanAutopayDetails}: <strong>{activeMandate.merchant}</strong>
                {" · "}{money(activeMandate.amount)} / {activeMandate.frequency}
              </p>
              <small>{t.scanAutopayCaution}</small>
            </div>
          ) : (
            <div className="autopay-no-match"><Check size={15} />{t.scanNoAutopay}</div>
          )}
          {mockFlagged && (
            <div className="scan-mock-flag-warning" role="alert">
              <div className="autopay-warning-heading"><ShieldAlert size={16} />{t.scanMockFlagTitle}</div>
              <p>{t.scanMockFlagDetails}</p>
            </div>
          )}

          {!decision && (
            <>
              <p className="scan-review-reminder">{t.scanReviewReminder}</p>
              <div className="scan-decision-actions">
                <button className="scan-cancel-button" type="button" onClick={cancelPayment}>
                  <X size={16} />{t.scanCancelPayment}
                </button>
                <button className="scan-confirm-button" type="button" onClick={confirmPayment} disabled={!canConfirm}>
                  <Check size={16} />{t.scanConfirmPay}
                </button>
              </div>
            </>
          )}
          {decision === "paid" && (
            <div className="scan-decision-result scan-result-success" role="status">
              <Check size={17} />{t.scanPaymentSimulated}
            </div>
          )}
          {decision === "cancelled" && (
            <div className="scan-decision-result scan-result-cancelled" role="status">
              <X size={17} />{t.scanPaymentCancelled}
            </div>
          )}
          <p className="scan-safety-note">{t.noRealPaymentSent}</p>
          {decision && (
            <button className="scan-again-button" type="button" onClick={resetScan}>{t.scanAgain}</button>
          )}
        </section>
      )}
      <div className="voice-disclaimer"><span className="demo-tag"><span className="demo-dot" />{t.mockLabel}</span></div>
    </main>
  );
}
