import Link from "next/link";
import type { ReactNode } from "react";

import { Button } from "@/components/Button";
import { type Column, DataTable } from "@/components/DataTable";
import type { EventRow } from "@/features/activity/view";

import styles from "./home.module.css";
import { type CardState, headline, type HomeCard, type latest } from "./view";

/** The platform's home page, presentational only: every word comes from `view.ts`. */

/** A sign and a word, never a colour alone. A plain count has neither. */
const MARKS: Record<Exclude<CardState, "count">, { tone: string; symbol: string; word: string }> = {
  problem: { tone: "danger", symbol: "▲", word: "Needs attention" },
  unavailable: { tone: "warning", symbol: "?", word: "Unavailable" },
  checking: { tone: "neutral", symbol: "…", word: "Checking" },
  good: { tone: "positive", symbol: "✓", word: "All right" },
};

function Mark({ state }: { state: CardState }) {
  if (state === "count") return null;
  const { tone, symbol, word } = MARKS[state];
  return (
    <span className={`status status-${tone}`}>
      <span aria-hidden="true">{symbol}</span> {word}
    </span>
  );
}

const COLUMNS: readonly Column<EventRow>[] = [
  { key: "at", header: "Time", cell: (e) => e.at },
  { key: "what", header: "What happened", cell: (e) => e.description },
  { key: "severity", header: "Severity", cell: (e) => (e.critical ? <strong>{e.severity}</strong> : e.severity) },
  { key: "by", header: "By", cell: (e) => e.by, secondary: true },
];

export interface Marking {
  busy: string | null;
  onMark: (kind: string) => void;
}

interface Props {
  cards: readonly HomeCard[];
  activity: ReturnType<typeof latest>;
  firstStart: boolean;
  marking: Marking;
  /** What became of the last mark. */
  message?: ReactNode;
}

function Card({ card, marking }: { card: HomeCard; marking: Marking }) {
  return (
    <section className={`panel ${styles.card}`} aria-labelledby={`home-${card.id}`}>
      <h2 id={`home-${card.id}`}>{card.title}</h2>
      <Mark state={card.state} />
      {card.lines.map((line) => (
        <p key={line}>{line}</p>
      ))}
      {card.machine?.map((line) => (
        <div key={line.kind}>
          <p>{line.text}</p>
          {line.advice === null ? null : <p className="muted">{line.advice}</p>}
          {line.seen ? null : (
            <Button
              onClick={() => marking.onMark(line.kind)}
              disabled={marking.busy !== null}
              aria-busy={marking.busy === line.kind}
              aria-label={`Mark as seen: ${line.text.split(".")[0]}`}
            >
              Mark as seen
            </Button>
          )}
        </div>
      ))}
      {card.link === null ? null : (
        <p>
          <Link href={card.link.href}>{card.link.text}</Link>
        </p>
      )}
    </section>
  );
}

export function AdminHome({ cards, activity, firstStart, marking, message }: Props) {
  const top = headline(cards);
  return (
    <div className="page stack">
      <h1>The platform</h1>
      <p className={styles.headline} role="status">
        <Mark state={top.state} /> {top.text}
      </p>
      <p className="muted">
        Balances, orders and positions belong to each account and are not shown here. An account&apos;s own alerts are in its account view.
      </p>
      {message}
      {firstStart ? (
        <section className="panel" aria-label="What to do next">
          <h2>Nobody else is here yet</h2>
          <p>
            You are the only user. To let somebody in, <Link href="/users">make an invitation</Link> and send them its link. They
            get an account of their own, which starts stopped.
          </p>
        </section>
      ) : null}
      <div className={styles.cards}>
        {cards.map((card) => (
          <Card key={card.id} card={card} marking={marking} />
        ))}
      </div>
      {activity === null ? null : (
        <section className="panel" aria-label="Latest activity">
          <h2>Latest activity</h2>
          <DataTable
            caption="Latest activity"
            hideCaption
            columns={COLUMNS}
            rowKey={(e) => e.reference}
            state={
              activity.kind === "ready"
                ? activity.rows.length > 0
                  ? { kind: "ready", data: activity.rows }
                  : { kind: "empty", message: "Nothing is recorded yet." }
                : { kind: activity.kind === "checking" ? "loading" : "unavailable" }
            }
          />
          <p>
            <Link href="/activity">See all activity</Link>
          </p>
        </section>
      )}
    </div>
  );
}
