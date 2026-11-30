"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useUiLang } from "@/components/UiLangProvider";
import { api, type CustomerSummary } from "@/lib/api";
import {
  buildRecordsHref,
  buildTurnsQuery,
  dayLabelKind,
  EMPTY_TURN_FILTERS,
  formatDayKey,
  groupByIstDay,
  istTime,
  nextBefore,
  normalizeList,
  TURN_TYPES,
  TURNS_PAGE_SIZE,
  type TurnFilters,
  type TurnRow,
} from "@/lib/records";

import { Unavailable } from "./shared";

// Baatcheet tab: the conversation log (B-5, GET /api/turns) as a chat-style timeline grouped by
// IST day. The shopkeeper's own words sit right in a --surface-2 bubble; the assistant's reply
// (already in the shop's language) sits left. Read-only. If the log endpoint is missing or
// fails, the tab says the history is not available yet.

interface Props {
  customers: CustomerSummary[] | null;
}

// `key` ties a result to the request that produced it, so a result for old filters is never shown.
type State =
  | { kind: "loading" }
  | { kind: "unavailable"; key: string; detail: string | null }
  | { kind: "ready"; key: string; rows: TurnRow[]; hasMore: boolean };

const SEARCH_DELAY_MS = 300;

function Turn({ row, customerName }: { row: TurnRow; customerName: string | null }) {
  const { t } = useUiLang();
  const entryId = row.entry_ids && row.entry_ids.length > 0 ? row.entry_ids[0] : null;
  return (
    <li className="rec-turn">
      <div className="rec-bubble rec-bubble-me">
        <p className="rec-bubble-text">{row.input_text}</p>
        <div className="rec-bubble-foot hint">
          <span>{t(row.source === "voice" ? "records.bt.voice" : "records.bt.text")}</span>
          <time dateTime={row.created_at}>{istTime(row.created_at)}</time>
        </div>
      </div>
      <div className="rec-bubble rec-bubble-bot">
        <p className="rec-bubble-text">{row.reply_text}</p>
        <div className="rec-bubble-foot hint">
          {customerName && <span>{customerName}</span>}
          <span className="chip chip-neutral">{row.status}</span>
          {row.customer_id && (
            <Link
              href={buildRecordsHref({
                tab: "khata",
                customer: row.customer_id,
                sub: "whatsapp",
                entry: entryId,
              })}
            >
              {t("records.bt.openEntry")}
            </Link>
          )}
        </div>
      </div>
    </li>
  );
}

export function BaatcheetTab({ customers }: Props) {
  const { t } = useUiLang();
  const [filters, setFilters] = useState<TurnFilters>(EMPTY_TURN_FILTERS);
  const [searchText, setSearchText] = useState("");
  const [loaded, setLoaded] = useState<State>({ kind: "loading" });
  const [loadingMore, setLoadingMore] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [nowIso] = useState(() => new Date().toISOString());
  const activeKey = useRef("");

  // The search box feeds the filters ~300 ms after the last keystroke.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setFilters((current) => (current.q === searchText ? current : { ...current, q: searchText }));
    }, SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [searchText]);

  const queryKey = buildTurnsQuery(filters);
  const requestKey = `${attempt}:${queryKey}`;
  const state: State =
    loaded.kind !== "loading" && loaded.key === requestKey ? loaded : { kind: "loading" };

  useEffect(() => {
    const controller = new AbortController();
    activeKey.current = requestKey;
    api<unknown>(`/api/turns?${queryKey}`, { signal: controller.signal }).then(
      (result) => {
        if (result.ok) {
          const rows = normalizeList<TurnRow>(result.data);
          setLoaded({
            kind: "ready",
            key: requestKey,
            rows,
            hasMore: rows.length >= TURNS_PAGE_SIZE,
          });
        } else {
          setLoaded({
            kind: "unavailable",
            key: requestKey,
            detail: result.status === 404 ? null : result.error,
          });
        }
      },
      () => {
        // Aborted: the filters changed or the tab closed.
      },
    );
    return () => controller.abort();
  }, [queryKey, requestKey]);

  const loadMore = useCallback(async () => {
    if (state.kind !== "ready" || loadingMore) return;
    const before = nextBefore(state.rows);
    if (!before) return;
    const key = requestKey;
    setLoadingMore(true);
    const result = await api<unknown>(`/api/turns?${buildTurnsQuery(filters, { before })}`);
    setLoadingMore(false);
    if (activeKey.current !== key) return; // the filters changed meanwhile
    if (!result.ok) {
      setLoaded({ kind: "unavailable", key, detail: result.error });
      return;
    }
    const page = normalizeList<TurnRow>(result.data);
    setLoaded((current) =>
      current.kind === "ready" && current.key === key
        ? {
            kind: "ready",
            key,
            rows: [...current.rows, ...page],
            hasMore: page.length >= TURNS_PAGE_SIZE,
          }
        : current,
    );
  }, [state, loadingMore, requestKey, filters]);

  const names = useMemo(() => {
    const map = new Map<string, string>();
    for (const row of customers ?? []) map.set(row.id, row.name);
    return map;
  }, [customers]);

  const groups = useMemo(
    () => (state.kind === "ready" ? groupByIstDay(state.rows) : []),
    [state],
  );

  function dayTitle(day: string): string {
    const kind = dayLabelKind(day, nowIso);
    if (kind === "today") return t("records.bt.today");
    if (kind === "yesterday") return t("records.bt.yesterday");
    return formatDayKey(day);
  }

  return (
    <div className="rec-chat">
      <div className="rec-filters card">
        <div className="field">
          <label htmlFor="rec-bt-q">{t("records.bt.search")}</label>
          <input
            id="rec-bt-q"
            type="search"
            className="input"
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
            placeholder={t("records.bt.search")}
          />
        </div>
        <div className="field">
          <label htmlFor="rec-bt-from">{t("records.bt.from")}</label>
          <input
            id="rec-bt-from"
            type="date"
            className="input"
            value={filters.dateFrom}
            max={filters.dateTo || undefined}
            onChange={(event) => setFilters({ ...filters, dateFrom: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="rec-bt-to">{t("records.bt.to")}</label>
          <input
            id="rec-bt-to"
            type="date"
            className="input"
            value={filters.dateTo}
            min={filters.dateFrom || undefined}
            onChange={(event) => setFilters({ ...filters, dateTo: event.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="rec-bt-customer">{t("records.bt.customer")}</label>
          <select
            id="rec-bt-customer"
            value={filters.customerId}
            onChange={(event) => setFilters({ ...filters, customerId: event.target.value })}
          >
            <option value="">{t("records.bt.customer.all")}</option>
            {(customers ?? []).map((row) => (
              <option key={row.id} value={row.id}>
                {row.area ? `${row.name} · ${row.area}` : row.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="rec-bt-type">{t("records.bt.type")}</label>
          <select
            id="rec-bt-type"
            value={filters.type}
            onChange={(event) => setFilters({ ...filters, type: event.target.value })}
          >
            <option value="">{t("records.bt.type.all")}</option>
            {TURN_TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`records.bt.type.${type}`)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {state.kind === "loading" && <p className="hint">{t("common.loading")}</p>}
      {state.kind === "unavailable" && (
        <Unavailable detail={state.detail} onRetry={() => setAttempt((n) => n + 1)} />
      )}
      {state.kind === "ready" && state.rows.length === 0 && (
        <div className="empty-state">
          <p>{t("records.bt.empty")}</p>
        </div>
      )}
      {state.kind === "ready" &&
        groups.map((group) => (
          <section key={group.day} className="rec-day" aria-label={dayTitle(group.day)}>
            <h2 className="rec-day-title">{dayTitle(group.day)}</h2>
            <ul className="rec-turns">
              {group.rows.map((row) => (
                <Turn
                  key={row.id ?? `${row.turn_id}-${row.created_at}`}
                  row={row}
                  customerName={row.customer_id ? (names.get(row.customer_id) ?? null) : null}
                />
              ))}
            </ul>
          </section>
        ))}
      {state.kind === "ready" && state.hasMore && (
        <div className="rec-more">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => void loadMore()}
            disabled={loadingMore}
          >
            {loadingMore ? t("records.bt.loadingMore") : t("records.bt.more")}
          </button>
        </div>
      )}
    </div>
  );
}
