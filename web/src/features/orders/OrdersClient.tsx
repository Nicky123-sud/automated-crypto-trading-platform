"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { createClient } from "@/api/client";

import { FillList, OrderList } from "./Orders";
import {
  type FillRowView,
  type ListView,
  type OrderRowView,
  appended,
  fillsView,
  gateForSession,
  ordersView,
  singleFlight,
} from "./view";

type Client = ReturnType<typeof createClient>;

/**
 * Reads the session first: only the viewer context with an active account shows orders; the API
 * enforces the same rule (another account is 404). A 401 sends the browser to the login page.
 * Nothing is cached or kept in storage.
 */
export function OrdersClient() {
  const router = useRouter();
  const client: Client = useMemo(() => createClient(), []);
  const [account, setAccount] = useState<string | null>(null);
  const [orders, setOrders] = useState<ListView<OrderRowView>>({ kind: "checking" });
  const [fills, setFills] = useState<ListView<FillRowView>>({ kind: "checking" });
  const [loadingOrders, setLoadingOrders] = useState(false);
  const [loadingFills, setLoadingFills] = useState(false);

  useEffect(() => {
    let live = true;
    void (async () => {
      const session = await client.session();
      const refused =
        session.ok || session.status === 401
          ? gateForSession(
              session.ok ? session.data.context : null,
              session.ok ? session.data.active_account_id : null,
            )
          : { kind: "unavailable" as const };
      if (!live) return;
      if (refused?.kind === "signin") {
        router.replace("/login");
        return;
      }
      if (refused || !session.ok || !session.data.active_account_id) {
        const shown = refused ?? { kind: "unavailable" as const };
        setOrders(shown);
        setFills(shown);
        return;
      }
      const id = session.data.active_account_id;
      const [o, f] = await Promise.all([client.orders(id), client.fills(id)]);
      if (!live) return;
      setAccount(id);
      setOrders(ordersView(o));
      setFills(fillsView(f));
    })();
    return () => {
      live = false;
    };
  }, [client, router]);

  const moreOrders = useCallback(async () => {
    if (!account || orders.kind !== "ready" || !orders.nextCursor) return;
    const next = ordersView(await client.orders(account, orders.nextCursor));
    setOrders((shown) => appended(shown, next));
  }, [account, client, orders]);

  const moreFills = useCallback(async () => {
    if (!account || fills.kind !== "ready" || !fills.nextCursor) return;
    const next = fillsView(await client.fills(account, fills.nextCursor));
    setFills((shown) => appended(shown, next));
  }, [account, client, fills]);

  // One page request at a time per list (the flags survive the re-render a tap causes).
  const ordersInFlight = useRef(false);
  const fillsInFlight = useRef(false);
  const pageOrders = useCallback(
    () => singleFlight(ordersInFlight, moreOrders, setLoadingOrders),
    [moreOrders],
  );
  const pageFills = useCallback(
    () => singleFlight(fillsInFlight, moreFills, setLoadingFills),
    [moreFills],
  );

  return (
    <main className="page">
      <nav className="crumbs">
        <Link href="/">Home</Link>
      </nav>
      <OrderList view={orders} onMore={() => void pageOrders()} loading={loadingOrders} />
      <FillList view={fills} onMore={() => void pageFills()} loading={loadingFills} />
    </main>
  );
}
