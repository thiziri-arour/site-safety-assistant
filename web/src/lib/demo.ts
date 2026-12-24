import { useQuery } from "@tanstack/react-query";

import { api } from "../api/client";

export type DemoInfo = { demo: false } | { demo: true; email: string; password: string };

// tells the website if it runs as the public online demo
export function useDemo() {
  const { data } = useQuery({
    queryKey: ["demo"],
    queryFn: () => api.get<DemoInfo>("/demo"),
    staleTime: Infinity,
    retry: false,
  });
  return data;
}
