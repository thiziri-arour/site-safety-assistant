// live updates pushed by the API (server-sent events): new incidents and video progress
import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { tokenStore } from "../api/client";
import type { Incident, Run } from "../api/types";
import { TYPE_LABEL } from "./format";
import { useToast } from "./toast";

interface LiveState {
  connected: boolean;
  feed: Incident[];
}

const LiveContext = createContext<LiveState>({ connected: false, feed: [] });

export function LiveProvider({ children }: { children: ReactNode }) {
  const [connected, setConnected] = useState(false);
  const [feed, setFeed] = useState<Incident[]>([]);
  const queryClient = useQueryClient();
  const toast = useToast();

  useEffect(() => {
    const token = tokenStore.get();
    if (!token) return;
    const source = new EventSource(`/api/events?token=${encodeURIComponent(token)}`);
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false); // the browser reconnects by itself

    source.addEventListener("incident", (e) => {
      const incident: Incident = JSON.parse((e as MessageEvent).data);
      setFeed((list) => [incident, ...list].slice(0, 30));
      queryClient.invalidateQueries({ queryKey: ["incidents"] });
      queryClient.invalidateQueries({ queryKey: ["stats"] });
      if (incident.severity === "high") {
        toast({
          tone: "danger",
          title: `${TYPE_LABEL[incident.type]} - ${incident.area}`,
          text: incident.zone ? `Worker inside "${incident.zone}"` : undefined,
          link: `/incidents/${incident.id}`,
        });
      }
    });

    source.addEventListener("run", (e) => {
      const run: Run = JSON.parse((e as MessageEvent).data);
      queryClient.setQueryData<Run[]>(["runs"], (runs) =>
        runs?.some((r) => r.id === run.id) ? runs.map((r) => (r.id === run.id ? run : r)) : [run, ...(runs ?? [])],
      );
      if (run.status === "done") {
        queryClient.invalidateQueries({ queryKey: ["runs"] });
        toast({ tone: "success", title: "Video analyzed", text: `${run.filename}: ${run.violations} incident(s)` });
      }
      if (run.status === "failed") toast({ tone: "error", title: "Analysis failed", text: run.error ?? run.filename });
    });

    return () => source.close();
  }, [queryClient, toast]);

  return <LiveContext.Provider value={{ connected, feed }}>{children}</LiveContext.Provider>;
}

export const useLive = () => useContext(LiveContext);
