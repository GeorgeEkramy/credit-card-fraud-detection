import { useQuery } from "@tanstack/react-query";
import { get } from "./api";
import type { Drift, ModelCard, Sample, Summary } from "./types";

export const useModel = () =>
  useQuery({ queryKey: ["model"], queryFn: () => get<ModelCard>("/model"), staleTime: Infinity });

export const useSamples = () =>
  useQuery({ queryKey: ["samples"], queryFn: () => get<Sample[]>("/model/samples"), staleTime: Infinity });

export const useSummary = () =>
  useQuery({ queryKey: ["summary"], queryFn: () => get<Summary>("/predictions/summary"), refetchInterval: 15_000 });

export const useDrift = () => useQuery({ queryKey: ["drift"], queryFn: () => get<Drift>("/model/drift") });
