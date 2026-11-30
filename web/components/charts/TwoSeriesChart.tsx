"use client";

import { useUiLang } from "@/components/UiLangProvider";
import type { SeriesDay } from "@/lib/api";
import {
  dateTickIndexes,
  linePoints,
  peakIndex,
  pointsAttr,
  seriesMax,
  shortDay,
  yAxis,
} from "@/lib/chart";
import { formatINR } from "@/lib/money";

// The Dashboard 30-day chart (DESIGN.md section 5): udhaar given vs payments received, as inline
// SVG (no chart library, no CDN). Values are the backend's integer paise; this file only scales
// them to pixels. The two lines differ by style as well as color: udhaar is a solid line with
// round markers, payments a dashed line with square markers.

const WIDTH = 560;
const HEIGHT = 260;
const BOX = { left: 80, top: 12, width: 460, height: 180 };
const BOTTOM = BOX.top + BOX.height;
const RIGHT = BOX.left + BOX.width;
const TICK_FONT = 12;

function LegendSwatch({ kind }: { kind: "udhaar" | "payment" }) {
  return (
    <svg width="34" height="14" viewBox="0 0 34 14" aria-hidden="true" focusable="false">
      {kind === "udhaar" ? (
        <>
          <line x1="2" y1="7" x2="32" y2="7" stroke="var(--primary)" strokeWidth="2.5" />
          <circle cx="17" cy="7" r="4" fill="var(--primary)" />
        </>
      ) : (
        <>
          <line
            x1="2"
            y1="7"
            x2="32"
            y2="7"
            stroke="var(--success)"
            strokeWidth="2.5"
            strokeDasharray="5 3"
          />
          <rect x="13" y="3" width="8" height="8" fill="var(--success)" />
        </>
      )}
    </svg>
  );
}

export function TwoSeriesChart({ days }: { days: readonly SeriesDay[] }) {
  const { t } = useUiLang();

  const udhaar = days.map((d) => d.udhaar_paise);
  const payment = days.map((d) => d.payment_paise);
  const axis = yAxis(seriesMax(udhaar, payment));
  const udhaarPoints = linePoints(udhaar, axis.max, BOX);
  const paymentPoints = linePoints(payment, axis.max, BOX);
  const xTicks = dateTickIndexes(days.length, 5);

  const peakU = peakIndex(udhaar);
  const peakP = peakIndex(payment);
  const parts: string[] = [];
  if (peakU >= 0) {
    parts.push(
      t("dashboard.chart.peakUdhaar", {
        day: shortDay(days[peakU].day),
        amount: formatINR(udhaar[peakU]),
      }),
    );
  }
  if (peakP >= 0) {
    parts.push(
      t("dashboard.chart.peakPayment", {
        day: shortDay(days[peakP].day),
        amount: formatINR(payment[peakP]),
      }),
    );
  }
  const noData = peakU < 0 && peakP < 0;
  const summary = noData ? t("dashboard.chart.noData") : parts.join(" ");

  const title = t("dashboard.chart.title");
  const udhaarLabel = t("dashboard.chart.udhaar");
  const paymentLabel = t("dashboard.chart.payment");

  return (
    <div className="chart">
      <svg
        className="chart-svg"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-labelledby="chart-title chart-desc"
        preserveAspectRatio="xMidYMid meet"
      >
        <title id="chart-title">{title}</title>
        <desc id="chart-desc">{summary}</desc>

        {axis.ticks.map((tick) => {
          const y = BOTTOM - (BOX.height * tick) / axis.max;
          return (
            <g key={tick}>
              <line
                x1={BOX.left}
                x2={RIGHT}
                y1={y}
                y2={y}
                stroke="var(--border)"
                strokeWidth="1"
              />
              <text
                x={BOX.left - 8}
                y={y + 4}
                textAnchor="end"
                fontSize={TICK_FONT}
                fill="var(--text-muted)"
              >
                {formatINR(tick)}
              </text>
            </g>
          );
        })}

        <line x1={BOX.left} x2={RIGHT} y1={BOTTOM} y2={BOTTOM} stroke="var(--text-muted)" />

        {xTicks.map((index) => (
          <text
            key={days[index].day}
            x={udhaarPoints[index].x}
            y={BOTTOM + 20}
            textAnchor={index === 0 ? "start" : index === days.length - 1 ? "end" : "middle"}
            fontSize={TICK_FONT}
            fill="var(--text-muted)"
          >
            {shortDay(days[index].day)}
          </text>
        ))}

        <text
          x={BOX.left + BOX.width / 2}
          y={HEIGHT - 8}
          textAnchor="middle"
          fontSize={TICK_FONT}
          fill="var(--text-muted)"
        >
          {t("dashboard.chart.axisX")}
        </text>
        <text
          x={14}
          y={BOX.top + BOX.height / 2}
          textAnchor="middle"
          fontSize={TICK_FONT}
          fill="var(--text-muted)"
          transform={`rotate(-90 14 ${BOX.top + BOX.height / 2})`}
        >
          {t("dashboard.chart.axisY")}
        </text>

        {paymentPoints.length > 0 && (
          <polyline
            points={pointsAttr(paymentPoints)}
            fill="none"
            stroke="var(--success)"
            strokeWidth="2.5"
            strokeDasharray="6 4"
            strokeLinejoin="round"
          />
        )}
        {udhaarPoints.length > 0 && (
          <polyline
            points={pointsAttr(udhaarPoints)}
            fill="none"
            stroke="var(--primary)"
            strokeWidth="2.5"
            strokeLinejoin="round"
          />
        )}

        {paymentPoints.map((p, index) => (
          <rect
            key={`p-${days[index].day}`}
            x={p.x - 3}
            y={p.y - 3}
            width="6"
            height="6"
            fill="var(--success)"
          >
            <title>{`${shortDay(days[index].day)}: ${paymentLabel} ${formatINR(payment[index])}`}</title>
          </rect>
        ))}
        {udhaarPoints.map((p, index) => (
          <circle
            key={`u-${days[index].day}`}
            cx={p.x}
            cy={p.y}
            r="3"
            fill="var(--primary)"
          >
            <title>{`${shortDay(days[index].day)}: ${udhaarLabel} ${formatINR(udhaar[index])}`}</title>
          </circle>
        ))}
      </svg>

      <ul className="chart-legend">
        <li>
          <LegendSwatch kind="udhaar" />
          <span>{udhaarLabel}</span>
        </li>
        <li>
          <LegendSwatch kind="payment" />
          <span>{paymentLabel}</span>
        </li>
      </ul>
      {noData && <p className="hint">{summary}</p>}
    </div>
  );
}
