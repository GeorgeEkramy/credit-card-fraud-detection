/** Mirrors the API's response models. */

export type Role = "analyst" | "admin";
export type Verdict = "confirmed_fraud" | "false_positive";

export interface Session {
  access_token: string;
  username: string;
  role: Role;
  /** Sent once, when an account is made or its password reset. */
  recovery_code?: string | null;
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

export type GuardAction = "approve" | "review" | "block";

export interface GuardPayment {
  card_id: string;
  amount: number;
  merchant: string;
  category: string;
  currency: string;
  at?: string;
}

export interface GuardDecision extends GuardPayment {
  id: number;
  at: string;
  probability: number;
  action: GuardAction;
  expected_costs: Record<GuardAction, number>;
  reasons: Contribution[];
  history_size: number;
  model_version: string;
  verdict?: Verdict | null;
}

export interface GuardPolicy {
  gross_margin: number;
  dispute_fee: number;
  operations_overhead: number;
  churn_penalty: number;
  review_cost: number;
  card_issuer: boolean;
  country: string;
  currency: string;
}

export interface GuardOutcome {
  policy: GuardPolicy;
  outcome: {
    cost: number;
    cost_approving_everything: number;
    recall: number;
    precision: number;
    review_share: number;
    block_share: number;
  };
  payments: number;
}
