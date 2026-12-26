import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, FillItem, FillPage, OrderItem, OrderPage } from "@/api/client";

import { FillList, OrderList } from "./Orders";
import { appended, fillsView, gateForSession, label, ordersView, singleFlight } from "./view";

function text(markup: string): string {
  return markup.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
}

const ORDER_ID = "6f1c2a52-0000-4000-8000-0000000000aa";

/** Sample fixtures shaped like S4-16 Part A's answers (testnet, the only recorded venue). */
function order(overrides: Partial<OrderItem> = {}): OrderItem {
  return {
    id: ORDER_ID,
    pair: "BTC/USDT",
    side: "buy",
    type: "limit",
    quantity: "0.00200000",
    price: "50000.01",
    state: "partially_filled",
    filled_quantity: "0.001",
    created_at: "2026-12-14T12:01:00Z",
    updated_at: "2026-12-14T12:02:00Z",
    source: "testnet",
    ...overrides,
  };
}

function fill(overrides: Partial<FillItem> = {}): FillItem {
  return {
    order_id: ORDER_ID,
    quantity: "0.001",
    price: "50000.5",
    fee: "0.0000001",
    fee_asset: "BTC",
    filled_at: "2026-12-14T12:04:00Z",
    source: "testnet",
    ...overrides,
  };
}

const orders = (items: OrderItem[], next: string | null = null): ApiResult<OrderPage> => ({
  ok: true,
  data: { items, next_cursor: next, as_of: "2026-12-14T12:05:00Z" },
});
const fills = (items: FillItem[], next: string | null = null): ApiResult<FillPage> => ({
  ok: true,
  data: { items, next_cursor: next, as_of: "2026-12-14T12:05:00Z" },
});
const DOWN = { ok: false as const, status: 0, code: "unavailable" };

describe("labels (A40)", () => {
  it("maps testnet and simulated, and everything else to unavailable, never live", () => {
    expect(label("testnet")).toBe("TESTNET");
    expect(label("simulated")).toBe("SIMULATED");
    for (const raw of ["live", "LIVE", "", null, undefined, "binance"]) {
      expect(label(raw)).toBe("UNAVAILABLE");
    }
  });

  it("shows every row with its label", () => {
    const shown = text(
      renderToStaticMarkup(<OrderList view={ordersView(orders([order(), order({ source: "live" as never })]))} />),
    );
    expect(shown).toContain("TESTNET");
    expect(shown).toContain("UNAVAILABLE");
    expect(shown).not.toContain("LIVE");
  });
});

describe("values", () => {
  it("shows the order as Decimal strings, newest first as served", () => {
    const shown = text(renderToStaticMarkup(<OrderList view={ordersView(orders([order()]))} />));
    expect(shown).toContain("buy BTC/USDT");
    expect(shown).toContain("0.00200000");
    expect(shown).toContain("50000.01");
    expect(shown).toContain("partially filled");
    expect(shown).toContain("Read at 2026-12-14T12:05:00Z");
  });

  it("shows a market order's price as market, never a number", () => {
    const shown = text(
      renderToStaticMarkup(<OrderList view={ordersView(orders([order({ type: "market", price: null })]))} />),
    );
    expect(shown).toContain("Price market");
  });

  it("shows a fill with its fee and asset", () => {
    const shown = text(renderToStaticMarkup(<FillList view={fillsView(fills([fill()]))} />));
    expect(shown).toContain("0.0000001 BTC");
    expect(shown).toContain("50000.5");
  });

  it("never shows an identifier", () => {
    const markup = renderToStaticMarkup(
      <>
        <OrderList view={ordersView(orders([order()]))} />
        <FillList view={fillsView(fills([fill()]))} />
      </>,
    );
    expect(markup).not.toContain(ORDER_ID);
    expect(markup).not.toMatch(/client.?order|exchange.?order|trade.?id/i);
  });
});

describe("empty and error states never invent a value (owner rule, 7 Dec 2026)", () => {
  it.each<[string, ApiResult<OrderPage>]>([
    ["unreachable", DOWN],
    ["503", { ok: false, status: 503, code: "unavailable" }],
    ["404", { ok: false, status: 404, code: "not_found" }],
    ["403", { ok: false, status: 403, code: "forbidden" }],
  ])("orders: %s shows no number", (_name, result) => {
    const shown = text(renderToStaticMarkup(<OrderList view={ordersView(result)} />));
    expect(shown).not.toMatch(/\d/);
    expect(shown.length).toBeGreaterThan(0);
  });

  it("an empty page says so and shows no row", () => {
    const shown = text(renderToStaticMarkup(<FillList view={fillsView(fills([]))} />));
    expect(shown).toContain("No fills are recorded for this account.");
    expect(renderToStaticMarkup(<FillList view={fillsView(fills([]))} />)).not.toContain("<li");
  });
});

describe("session gate", () => {
  it("needs the viewer context with an active account", () => {
    expect(gateForSession(null, null)).toEqual({ kind: "signin" });
    expect(gateForSession("admin", "a")).toEqual({ kind: "forbidden" });
    expect(gateForSession("viewer", null)).toEqual({ kind: "no_account" });
    expect(gateForSession("viewer", "a")).toBeNull();
  });
});

describe("paging", () => {
  it("offers older rows only while the API gives a cursor", () => {
    const withMore = renderToStaticMarkup(
      <OrderList view={ordersView(orders([order()], "c1"))} onMore={() => undefined} />,
    );
    expect(withMore).toContain("Show older");
    const last = renderToStaticMarkup(<OrderList view={ordersView(orders([order()]))} onMore={() => undefined} />);
    expect(last).not.toContain("Show older");
  });

  it("appends the next page and keeps the rows when it fails", () => {
    const first = ordersView(orders([order()], "c1"));
    const both = appended(first, ordersView(orders([order({ pair: "ETH/USDT" })])));
    expect(both.kind === "ready" && both.rows.map((r) => r.pair)).toEqual(["BTC/USDT", "ETH/USDT"]);
    const failed = appended(first, ordersView(DOWN));
    expect(failed.kind === "ready" && failed.rows.length).toBe(1);
    expect(failed.kind === "ready" && failed.nextCursor).toBeNull();
    const shown = text(renderToStaticMarkup(<OrderList view={failed} onMore={() => undefined} />));
    expect(shown).toContain("More could not be loaded");
  });
});

describe("Show older while a page is loading", () => {
  it("a second tap while a page is in flight does not request it again", async () => {
    let release: () => void = () => undefined;
    const flag = { current: false };
    const busy: boolean[] = [];
    let requests = 0;
    const load = () => {
      requests += 1;
      return new Promise<void>((resolve) => {
        release = resolve;
      });
    };
    const first = singleFlight(flag, load, (b) => busy.push(b));
    const second = singleFlight(flag, load, (b) => busy.push(b)); // the double tap
    expect(requests).toBe(1);
    release();
    await Promise.all([first, second]);
    expect(busy).toEqual([true, false]);
    expect(flag.current).toBe(false);
    const later = singleFlight(flag, load, (b) => busy.push(b)); // after the page arrived
    expect(requests).toBe(2);
    release();
    await later;
  });

  it("a failed page clears the in-flight state, so the button works again", async () => {
    const flag = { current: false };
    const busy: boolean[] = [];
    let requests = 0;
    const load = () => {
      requests += 1;
      return Promise.reject(new Error("network"));
    };
    await expect(singleFlight(flag, load, (b) => busy.push(b))).rejects.toThrow("network");
    expect(busy).toEqual([true, false]);
    expect(flag.current).toBe(false);
    await expect(singleFlight(flag, load, (b) => busy.push(b))).rejects.toThrow("network");
    expect(requests).toBe(2);
  });

  it("the button is disabled and says so while a page loads", () => {
    const view = ordersView(orders([order()], "c1"));
    const loading = renderToStaticMarkup(<OrderList view={view} onMore={() => undefined} loading />);
    expect(loading).toMatch(/<button[^>]*disabled=""[^>]*>Loading older…<\/button>/);
    expect(loading).toContain('aria-busy="true"');
    const idle = renderToStaticMarkup(<OrderList view={view} onMore={() => undefined} />);
    expect(idle).not.toContain("disabled");
    expect(text(idle)).toContain("Show older");
  });

  it("the fills button is disabled the same way", () => {
    const view = fillsView(fills([fill()], "c1"));
    const loading = renderToStaticMarkup(<FillList view={view} onMore={() => undefined} loading />);
    expect(loading).toMatch(/<button[^>]*disabled=""/);
  });
});

describe("the shared table (S2-15k)", () => {
  it("orders and fills are captioned tables, and every hidden column is in the row's details", () => {
    const list = renderToStaticMarkup(<OrderList view={ordersView(orders([order()]))} />);
    expect(list).toContain('<caption class="visually-hidden">Orders</caption>');
    for (const name of ["Filled", "Price", "Type", "Created"]) expect(list).toContain(`<dt>${name}</dt>`);
    expect(text(list)).toContain("Created 2026-12-14 12:01:00 UTC");
    expect(renderToStaticMarkup(<FillList view={fillsView(fills([fill()]))} />)).toContain("<dt>Fee</dt><dd>0.0000001 BTC</dd>");
  });

  it("a time or value that is missing is said, not guessed", () => {
    const shown = text(
      renderToStaticMarkup(<OrderList view={ordersView(orders([order({ created_at: "", price: null })]))} />),
    );
    expect(shown).toContain("Created unavailable");
    expect(shown).toContain("Price unavailable");
  });
});
