/* Секция TON-оплаты: инвойс (memo, сумма), подтверждение "Я оплатил",
   поллинг верификации. Платёж идёт в любом TON-кошельке по deep link,
   проверка - на бэкенде (docs/17). */

import { useEffect, useRef, useState } from "react";
import { Button } from "../components/controls";
import { apiCreateTonInvoice, apiVerifyTonInvoice, type TonInvoice } from "../api";
import { translate, type Lang, type TKey } from "../i18n";

type Status = "idle" | "creating" | "waiting" | "verifying" | "paid" | "error";

export function TonPaymentSection({
  lang,
  plan,
}: {
  lang: Lang;
  plan: "pro_month" | "pro_year";
}) {
  const t = (key: TKey) => translate(lang, key);
  const [invoice, setInvoice] = useState<TonInvoice | null>(null);
  const [status, setStatus] = useState<Status>("idle");
  const timer = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, []);

  async function create() {
    setStatus("creating");
    try {
      setInvoice(await apiCreateTonInvoice(plan));
      setStatus("waiting");
    } catch {
      setStatus("error");
    }
  }

  async function verify() {
    if (!invoice) return;
    setStatus("verifying");
    try {
      const { outcome } = await apiVerifyTonInvoice(invoice.reference);
      if (outcome === "paid" || outcome === "duplicate") {
        setStatus("paid");
        if (timer.current) window.clearInterval(timer.current);
        return;
      }
      if (outcome === "wrong_amount" || outcome === "error") {
        setStatus("error");
        return;
      }
      // pending/not_found: ждём финализации и опрашиваем снова
      setStatus("waiting");
      if (timer.current) window.clearInterval(timer.current);
      timer.current = window.setInterval(async () => {
        const res = await apiVerifyTonInvoice(invoice.reference).catch(() => null);
        if (!res) return;
        if (res.outcome === "paid" || res.outcome === "duplicate") {
          setStatus("paid");
          if (timer.current) window.clearInterval(timer.current);
        } else if (res.outcome === "wrong_amount") {
          setStatus("error");
          if (timer.current) window.clearInterval(timer.current);
        }
      }, 5000);
    } catch {
      setStatus("error");
    }
  }

  const deepLink = invoice
    ? `ton://transfer/${invoice.wallet}?amount=${invoice.jetton_gas}&text=${invoice.memo}`
    : "";

  return (
    <section className="card card--stack" aria-label="TON payment">
      <h3 className="card__title">TON / USDT</h3>

      {status === "idle" ? (
        <Button variant="secondary" onClick={create}>
          {lang === "ru" ? "Создать инвойс" : "Create invoice"}
        </Button>
      ) : null}

      {invoice && (status === "waiting" || status === "verifying") ? (
        <>
          <p className="screen__hint">
            {lang === "ru"
              ? `Переведите ${invoice.amount_usd} USDT на адрес ${invoice.wallet.slice(0, 12)}... с комментарием ${invoice.memo.slice(0, 8)}...`
              : `Send ${invoice.amount_usd} USDT to ${invoice.wallet.slice(0, 12)}... with comment ${invoice.memo.slice(0, 8)}...`}
          </p>
          <p className="screen__hint" style={{ wordBreak: "break-all", fontSize: "var(--text-xs)" }}>
            {invoice.memo}
          </p>
          <div style={{ display: "flex", gap: "var(--space-sm)" }}>
            <Button variant="secondary" onClick={() => window.open(deepLink, "_blank")}>
              {lang === "ru" ? "Открыть кошелёк" : "Open wallet"}
            </Button>
            <Button onClick={verify} loading={status === "verifying"}>
              {lang === "ru" ? "Я оплатил" : "I paid"}
            </Button>
          </div>
        </>
      ) : null}

      {status === "paid" ? (
        <p role="status">{lang === "ru" ? "Pro активирован" : "Pro activated"}</p>
      ) : null}

      {status === "error" ? (
        <>
          <p role="alert">{lang === "ru" ? "Платёж не подтверждён" : "Payment not confirmed"}</p>
          <Button variant="secondary" onClick={() => setStatus("idle")}>
            {t("error_retry")}
          </Button>
        </>
      ) : null}

      <p className="screen__hint">{t("disclaimer")}</p>
    </section>
  );
}
