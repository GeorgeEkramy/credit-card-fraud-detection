/** Mirrors the API's response models. */

export type Role = "analyst" | "admin";
export type Verdict = "confirmed_fraud" | "false_positive";

export interface Session {
  access_token: string;
  username: string;
  role: Role;
}

export interface Contribution {
  feature: string;
  value: number;
}

export interface Prediction {
  id: number;
  created_at: string;
  created_by: string;
  reference: string;
  amount: number;
  probability: number;
  flagged: boolean;
  threshold: number;
  model_version: string;
  contributions: Contribution[];
  verdict: Verdict | null;
  note: string;
  reviewed_by: string | null;
}

export interface PredictionPage {
  items: Prediction[];
  total: number;
}

export interface BatchResult extends PredictionPage {
  flagged: number;
}

export interface Summary {
  scored: number;
  flagged: number;
  flagged_amount: number;
  reviewed: number;
  confirmed_fraud: number;
}

export interface OperatingPoint {
  threshold: number;
  precision: number;
  recall: number;
  flagged: number;
  tp: number;
  fp: number;
  fn: number;
  cost: number;
}

export interface ModelCard {
  version: string;
  created_at: string;
  threshold: number;
  review_cost: number;
  members: string[];
  inputs: Record<string, { min: number; median: number; max: number }>;
  importance: Record<string, number>;
  metrics: {
    test: {
      pr_auc: number;
      pr_auc_ci95: [number, number];
      roc_auc: number;
      rows: number;
      frauds: number;
      cost_without_model: number;
      at_threshold: OperatingPoint;
    };
    leaderboard: { model: string; cv_pr_auc: number; cv_std: number; test_pr_auc: number; servable: boolean }[];
  };
  curves: { pr: [number, number][]; thresholds: OperatingPoint[] };
}

export type Transaction = Record<string, number>;

export interface Sample {
  label: 0 | 1;
  transaction: Transaction;
}

export interface Drift {
  sample: number;
  required: number;
  features: { feature: string; psi: number; status: "stable" | "watch" | "shifted" }[];
}

export interface AuditEvent {
  at: string;
  actor: string;
  action: string;
  detail: string;
  ip: string;
}

export interface UserAccount {
  id: number;
  username: string;
  role: Role;
  active: boolean;
}
