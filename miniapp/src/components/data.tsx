/* Дата-компоненты: CalorieRing, MacroBar, LimitBadge, MealCard, PlanCard.
   Все значения из токенов, цвет не единственный носитель смысла. */

import type { ReactNode } from "react";
import { IconEdit, IconTrash, IconWarning } from "./icons";

/* Hero: единственный ведущий элемент экрана (docs/13). */
export function CalorieRing({
  eaten,
  norm,
  loading = false,
}: {
  eaten: number;
  norm: number;
  loading?: boolean;
}) {
  const size = 208;
  const stroke = 14;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const pct = norm > 0 ? Math.min(eaten / norm, 1) : 0;
  const offset = circumference * (1 - pct);
  const left = Math.max(norm - eaten, 0);
  const state = loading ? "loading" : eaten > norm ? "over" : "default";

  return (
    <div className={`ring ring--${state}`}>
      {loading ? (
        <div className="ring__loading" role="status" aria-live="polite" />
      ) : (
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img"
             aria-label={`${eaten} of ${norm} kcal, ${left} kcal left`}>
          <circle cx={size / 2} cy={size / 2} r={radius}
                  className="ring__track" strokeWidth={stroke} fill="none" />
          <circle cx={size / 2} cy={size / 2} r={radius}
                  className="ring__value"
                  strokeWidth={stroke} fill="none"
                  strokeDasharray={circumference}
                  strokeDashoffset={offset}
                  strokeLinecap="round"
                  transform={`rotate(-90 ${size / 2} ${size / 2})`} />
          <text x="50%" y="47%" textAnchor="middle" className="ring__eaten">
            {eaten}
          </text>
          <text x="50%" y="63%" textAnchor="middle" className="ring__norm">
            / {norm}
          </text>
        </svg>
      )}
      <p className="ring__left">
        {left > 0 ? `${left} left` : `over by ${eaten - norm}`}
      </p>
    </div>
  );
}

export function MacroBar({
  label,
  value,
  target,
  colorVar,
}: {
  label: string;
  value: number;
  target: number;
  colorVar: string;
}) {
  const pct = target > 0 ? Math.min(Math.round((value / target) * 100), 999) : 0;
  const width = target > 0 ? Math.min((value / target) * 100, 100) : 0;
  return (
    <div className="macro">
      <div className="macro__head">
        <span className="macro__label">
          <span className="macro__dot" style={{ background: colorVar }} aria-hidden />
          {label}
        </span>
        <span className="macro__value">
          {value} / {target} г ({pct}%)
        </span>
      </div>
      <div className="macro__track" role="progressbar" aria-valuenow={pct}
           aria-valuemin={0} aria-valuemax={100} aria-label={label}>
        <div className="macro__fill" style={{ width: `${width}%`, background: colorVar }} />
      </div>
    </div>
  );
}

export function LimitBadge({
  used,
  limit,
  left,
  exhausted,
}: {
  used: number;
  limit: number;
  left: number;
  exhausted: boolean;
}) {
  return (
    <div className={`limit${exhausted ? " limit--warning" : ""}`} role="status">
      {exhausted ? <IconWarning /> : null}
      <span>
        {exhausted
          ? `${used}/${limit}`
          : `${left}/${limit}`}
      </span>
    </div>
  );
}

export function MealCard({
  dish,
  kcalRange,
  grams,
  eatenAt,
  lowConfidence,
  onDelete,
  onEdit,
}: {
  dish: string;
  kcalRange: string;
  grams: number;
  eatenAt: string;
  lowConfidence?: boolean;
  onDelete?: () => void;
  onEdit?: () => void;
}) {
  return (
    <article className="meal">
      <div className="meal__main">
        <h3 className="meal__dish">{dish}</h3>
        <p className="meal__meta">
          {kcalRange} ккал, {grams} г, {eatenAt}
        </p>
        {lowConfidence ? (
          <p className="meal__note">
            <IconWarning /> низкая уверенность, проверь порцию
          </p>
        ) : null}
      </div>
      <div className="meal__actions">
        <button type="button" className="iconbtn" onClick={onEdit}
                aria-label="Correct meal">
          <IconEdit />
        </button>
        <button type="button" className="iconbtn iconbtn--danger" onClick={onDelete}
                aria-label="Delete meal">
          <IconTrash />
        </button>
      </div>
    </article>
  );
}

export function PlanCard({
  title,
  price,
  note,
  selected,
  onSelect,
  action,
  onAction,
}: {
  title: string;
  price: string;
  note?: string;
  selected: boolean;
  onSelect: () => void;
  action: string;
  onAction: () => void;
}) {
  return (
    <div className={`plan${selected ? " plan--selected" : ""}`}>
      <button
        type="button"
        className="plan__radio"
        role="radio"
        aria-checked={selected}
        onClick={onSelect}
      >
        <span className="plan__dot" aria-hidden />
        <span className="plan__body">
          <span className="plan__title">{title}</span>
          <span className="plan__price">{price}</span>
          {note ? <span className="plan__note">{note}</span> : null}
        </span>
      </button>
      <button type="button" className="plan__cta" onClick={onAction}
              disabled={!selected}>
        {action}
      </button>
    </div>
  );
}

export function Card({
  title,
  children,
  action,
}: {
  title?: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="card">
      {title ? (
        <header className="card__head">
          <h2 className="card__title">{title}</h2>
          {action}
        </header>
      ) : null}
      {children}
    </section>
  );
}
