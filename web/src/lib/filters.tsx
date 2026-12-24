// period and area chosen in the top bar, shared by every page
import { createContext, useContext, useState, type ReactNode } from "react";

import { isoDay } from "./format";

export interface Filters {
  start: string;
  end: string;
  area: string;
}

const today = new Date();
const twoWeeksAgo = new Date(today.getTime() - 13 * 86400000);
const initial: Filters = { start: isoDay(twoWeeksAgo), end: isoDay(today), area: "" };

const FiltersContext = createContext<{ filters: Filters; setFilters: (f: Filters) => void }>({
  filters: initial,
  setFilters: () => {},
});

export function FiltersProvider({ children }: { children: ReactNode }) {
  const [filters, setFilters] = useState(initial);
  return <FiltersContext.Provider value={{ filters, setFilters }}>{children}</FiltersContext.Provider>;
}

export const useFilters = () => useContext(FiltersContext);

export const PRESETS: { label: string; days: number }[] = [
  { label: "Today", days: 1 },
  { label: "7 days", days: 7 },
  { label: "14 days", days: 14 },
  { label: "30 days", days: 30 },
];
