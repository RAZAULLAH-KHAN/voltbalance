import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { SystemInfo } from "../api/types";

/** Mode (experimenter/reviewer), machine info and runner busy state; polled every 2 s. */
export function useSystem() {
  return useQuery({
    queryKey: ["system"],
    queryFn: () => api.get<SystemInfo>("/system"),
    refetchInterval: 2000,
  });
}

export function useMode() {
  const { data } = useSystem();
  return {
    reviewer: data?.mode === "reviewer",
    busy: !!data?.busy,
    job: data?.current_job ?? null,
    machine: data?.machine,
  };
}
