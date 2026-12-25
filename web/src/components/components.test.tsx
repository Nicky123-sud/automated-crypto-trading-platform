/** S2-15i (#282): the eight data states, the fixed status words, and money without floats. */
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Button, IconButton } from "./Button";
import { ChartContainer } from "./ChartContainer";
import { DataTable } from "./DataTable";
import { DataView } from "./DataView";
import { confirmReady, ConfirmDialog, Dialog } from "./Dialog";
import { Amount, Percent, Pnl } from "./Figures";
import { DateRange, Filters, SearchField, SelectField } from "./Filters";
import { AlertBanner } from "./Messages";
import { MetricCard, type Metric } from "./MetricCard";
import { NavItem } from "./NavItem";
import { Pagination } from "./Pagination";
import { RiskStatusPanel, type RiskItem } from "./RiskStatusPanel";
import type { DataState } from "./state";
import { STATUS_WORDS, StatusBadge } from "./StatusBadge";
import { tabForKey, Tabs } from "./Tabs";
import { Tooltip } from "./Tooltip";

const html = (node: ReactNode) => renderToStaticMarkup(node);
const text = (node: ReactNode) => html(node).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
const nothing = () => undefined;

function states<T>(data: T): DataState<T>[] {
  return [
    { kind: "loading" },
    { kind: "ready", data },
    { kind: "empty", message: "Nothing is recorded." },
    { kind: "unavailable", reason: "the service did not answer" },
    { kind: "stale", data, since: "09:30:05 UTC" },
    { kind: "halted", data, reason: "daily loss limit" },
    { kind: "error", reason: "service unavailable" },
    { kind: "forbidden" },
  ];
}

const metric: Metric = {
  value: <Amount value="12450.2" unit="USDT" />,
  kind: "Realised, closed trades",
  source: "SIMULATED",
  asOf: "09:30:05 UTC",
};
interface Row {
  pair: string;
  price: string;
}
const rows: Row[] = [{ pair: "BTC/USDT", price: "12,450.20" }];
const columns = [
  { key: "pair", header: "Pair", cell: (r: Row) => r.pair },
  { key: "price", header: "Price (USDT)", cell: (r: Row) => r.price, numeric: true, secondary: true },
];
const risk: RiskItem[] = [{ name: "Equity", status: "WARNING", detail: "12,450.20 USDT" }];

const COMPONENTS: [string, (index: number) => ReactNode][] = [
  ["MetricCard", (i) => <MetricCard label="Net P&L" state={states(metric)[i]!} />],
  [
    "DataTable",
    (i) => <DataTable caption="Orders" columns={columns} rowKey={(r) => r.pair} state={states<readonly Row[]>(rows)[i]!} />,
  ],
  [
    "ChartContainer",
    (i) => (
      <ChartContainer
        title="Price"
        timeframe="one hour"
        unit="USDT"
        source="UNAVAILABLE"
        marketData
        asOf={null}
        state={states(rows)[i]!}
        summary={(r) => `Last close ${r[0]?.price}.`}
        table={() => <table />}
      >
        {() => <div role="img" aria-label="Candles" />}
      </ChartContainer>
    ),
  ],
  ["RiskStatusPanel", (i) => <RiskStatusPanel state={states<readonly RiskItem[]>(risk)[i]!} />],
];

describe.each(COMPONENTS)("%s in each of the eight states", (_name, component) => {
  const kinds = states(null).map((s, i) => [s.kind, i] as const);

  it.each(kinds)("%s", (kind, i) => {
    const shown = text(component(i));
    const words: Record<string, string> = {
      loading: "Loading",
      ready: "12,450.20",
      empty: "Nothing is recorded.",
      unavailable: "UNAVAILABLE : the service did not answer",
      stale: "STALE DATA since 09:30:05 UTC",
      halted: "HALTED daily loss limit",
      error: "could not be read: service unavailable",
      forbidden: "is not available in this view",
    };
    expect(shown).toContain(words[kind]);
    if (kind === "stale" || kind === "halted") {
      expect(shown).toContain("12,450.20");
    }
    if (!["ready", "stale", "halted"].includes(kind)) {
      expect(shown, "no number without data").not.toMatch(/\d/);
    }
  });
});

describe("DataView", () => {
  it("announces an error at once, and loading politely", () => {
    const view = (state: DataState<string>) => html(<DataView name="Orders" state={state}>{(d) => d}</DataView>);
    expect(view({ kind: "error" })).toContain('role="alert"');
    expect(view({ kind: "loading" })).toContain('role="status"');
  });

  it("says so when a halt carries no data", () => {
    const shown = text(<DataView name="x" state={{ kind: "halted", data: null, reason: null }}>{() => "never"}</DataView>);
    expect(shown).toContain("HALTED No reason was given.");
    expect(shown).not.toContain("never");
  });
});

describe("StatusBadge", () => {
  it.each(STATUS_WORDS)("%s has a symbol and its word", (word) => {
    expect(html(<StatusBadge status={word} />)).toMatch(new RegExp(`<span aria-hidden="true">.</span> ${word}</span>$`));
  });

  it.each(["PROTECTED", "LIVE", "running", "", "toString", null, undefined])("%s reads UNVERIFIED", (word) => {
    expect(text(<StatusBadge status={word} about="Bot" />)).toBe("Bot: ? UNVERIFIED");
  });

  it("STOPS CONFIRMED never reads as a guarantee", () => {
    const state = { kind: "ready" as const, data: [{ name: "Stops", status: "STOPS CONFIRMED", detail: "verified 14:02:05 UTC." }] };
    expect(text(<RiskStatusPanel state={state} />)).toContain("Not a guarantee against loss.");
  });
});

describe("figures", () => {
  it("keeps every digit of a value a float would change", () => {
    expect(text(<Amount value="9007199254740993.10" unit="USDT" />)).toBe("9,007,199,254,740,993.10 USDT");
  });

  it.each([null, undefined, "", "abc", "NaN"])("%s is the word UNAVAILABLE, never zero", (value) => {
    expect(text(<Amount value={value} unit="USDT" />)).toBe("UNAVAILABLE");
    expect(text(<Percent fraction={value} />)).toBe("UNAVAILABLE");
    expect(text(<Pnl value={value} unit="USDT" kind="realised" />)).toBe("UNAVAILABLE");
  });

  it("profit and loss carry a sign, an arrow and their kind", () => {
    expect(text(<Pnl value="12.5" unit="USDT" kind="realised" />)).toBe("▲ +12.50 USDT realised");
    expect(text(<Pnl value="-12.5" unit="USDT" kind="unrealised" />)).toBe("▼ −12.50 USDT unrealised");
    expect(text(<Pnl value="0E-18" unit="USDT" kind="realised" />)).toBe("0.00 USDT realised");
  });

  it("percentages use a true minus, and a plus only when asked", () => {
    expect(text(<Percent fraction="-0.011" />)).toBe("−1.10%");
    expect(text(<Percent fraction="0.0042" signed />)).toBe("+0.42%");
    expect(text(<Percent fraction="0" signed />)).toBe("0.00%");
  });
});

describe("DataTable", () => {
  const table = html(<DataTable caption="Orders" columns={columns} rowKey={(r) => r.pair} state={{ kind: "ready", data: rows }} />);

  it("has a caption and header cells with a scope, and right-aligns numbers", () => {
    expect(table).toContain("<caption>Orders</caption>");
    expect(table).toContain('<th scope="col">Pair</th>');
    expect(table).toContain('<th scope="row">BTC/USDT</th>');
    expect(table).toContain('<td class="num secondary">12,450.20</td>');
  });

  it("keeps a column hidden on phones reachable in the row's details", () => {
    expect(table).toContain("<dt>Price (USDT)</dt><dd>12,450.20</dd>");
  });
});

describe("navigation item", () => {
  it("a planned page is not a link and is announced as planned", () => {
    const item = <NavItem entry={{ label: "Markets", icon: "markets", href: null }} active={false} />;
    expect(html(item)).not.toMatch(/<a|href|tabindex/i);
    expect(html(item)).toContain('Markets</span><span class="visually-hidden">, planned, unavailable</span>');
  });

  it("the current page is marked, and a page of the other view is not a link", () => {
    const entry = { label: "Orders", icon: "orders" as const, href: "/orders" };
    expect(html(<NavItem entry={entry} active />)).toContain('aria-current="page"');
    const other = html(<NavItem entry={{ ...entry, otherView: "Account view" }} active={false} />);
    expect(other).not.toContain("<a");
    expect(other).toContain(", only in the account view");
  });
});

describe("keyboard and dialogs", () => {
  it.each([
    ["ArrowRight", 0, 1],
    ["ArrowRight", 2, 0],
    ["ArrowLeft", 0, 2],
    ["Home", 2, 0],
    ["End", 0, 2],
    ["a", 1, null],
  ])("tabs: %s from %i goes to %s", (key, from, to) => {
    expect(tabForKey(key, from, 3)).toBe(to);
  });

  it("only the current tab is in the tab order, and each names its panel", () => {
    const tabs = html(<Tabs label="Views" tabs={[{ key: "a", label: "A", content: "one" }, { key: "b", label: "B", content: "two" }]} />);
    expect(tabs.match(/role="tab"[^>]*tabindex="0"/g)).toHaveLength(1);
    expect(tabs.match(/role="tab"[^>]*tabindex="-1"/g)).toHaveLength(1);
    expect(tabs.match(/role="tabpanel"[^>]*hidden/g)).toHaveLength(1);
  });

  it("a tooltip is tied to a control the keyboard can reach", () => {
    const tip = html(<Tooltip text="More">Sharpe</Tooltip>);
    const id = /aria-describedby="([^"]+)"/.exec(tip)?.[1];
    expect(id).toBeTruthy();
    expect(tip).toContain(`role="tooltip" id="${id}"`);
  });

  it("a dialog is named by its title and holds nothing while closed", () => {
    const closed = html(<Dialog open={false} title="Menu" onClose={nothing}>secret</Dialog>);
    expect(closed).toMatch(/<dialog[^>]*aria-labelledby="([^"]+)"[\s\S]*<h2 id="\1">Menu/);
    expect(closed).not.toContain("secret");
  });

  it("a critical action stays disabled until its phrase is typed", () => {
    expect(confirmReady("", null)).toBe(true);
    expect(confirmReady("stop", "STOP")).toBe(false);
    expect(confirmReady(" STOP ", "STOP")).toBe(true);
    const dialog = html(
      <ConfirmDialog open title="Stop" confirmLabel="Stop now" phrase="STOP" onConfirm={nothing} onClose={nothing}>x</ConfirmDialog>,
    );
    expect(dialog).toMatch(/btn-destructive" disabled=""[^>]*>Stop now/);
  });
});

describe("controls and messages", () => {
  it("buttons never submit by accident, and an icon button has a name", () => {
    expect(html(<Button>Go</Button>)).toContain('type="button"');
    expect(html(<IconButton icon="close" label="Close" />)).toContain('aria-label="Close"');
  });

  it("a problem is said in a word and announced", () => {
    expect(html(<AlertBanner tone="danger">x</AlertBanner>)).toContain('role="alert"><strong>Problem:</strong>');
  });

  it("filters are a GET form with a label on every field", () => {
    const form = html(
      <Filters label="Filter orders">
        <SelectField name="pair" label="Pair" options={[{ value: "BTC/USDT", label: "BTC/USDT" }]} />
        <SearchField name="q" label="Search" />
        <DateRange from="2026-12-01" />
      </Filters>,
    );
    expect(form).toContain('method="get"');
    expect(form.match(/<label>/g)).toHaveLength(4);
  });

  it("paging is off while a page loads and gone when there is no more", () => {
    expect(html(<Pagination hasMore loading onMore={nothing} />)).toMatch(/disabled="" aria-busy="true"/);
    expect(html(<Pagination hasMore={false} loading={false} onMore={nothing} />)).toBe("");
    expect(text(<Pagination hasMore={false} loading={false} failed onMore={nothing} />)).toContain("could not be loaded");
  });
});
