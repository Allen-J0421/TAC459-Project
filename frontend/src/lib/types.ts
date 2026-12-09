export const SEVERITIES = [
  "No Offence",
  "Offence + No Card",
  "Offence + Yellow Card",
  "Offence + Red Card",
] as const;
export const ACTION_TYPES = [
  "Standing Tackle",
  "Tackle",
  "Holding",
  "Pushing",
  "Challenge",
  "Dive",
  "High Leg",
  "Elbowing",
  "Other",
] as const;
export const RESTARTS = ["Unknown", "Play On", "Direct Free Kick", "Indirect Free Kick", "Penalty Kick"] as const;

export type Severity = (typeof SEVERITIES)[number] | "Inconclusive";
export type ActionType = (typeof ACTION_TYPES)[number];
export type Restart = (typeof RESTARTS)[number];
export type Stage = "queued" | "perception" | "rules" | "reasoning" | "graph" | "done";
export type Status = "queued" | "running" | "done" | "error";
export type NodeType = "evidence" | "rule" | "inference" | "decision";
export type Relation = "supports" | "contradicts" | "applies_to" | "leads_to";

export interface Health {
  ok: boolean;
  mock: boolean;
  model: string;
  api_key_set: boolean;
  rules_grounded: boolean;
  laws: string[];
  max_views: number;
  max_upload_mb: number;
  max_total_upload_mb: number;
}

export interface Profile {
  id: string;
  name: string;
  email: string;
  soccer_level: string;
  use_case: string;
  role: string;
  team: string;
  bio: string;
  is_guest: boolean;
  has_password: boolean;
  created_at: string;
}

export type ProfileDetails = Pick<Profile, "name" | "email" | "soccer_level" | "use_case" | "role" | "team" | "bio">;

export interface Observation {
  id: string;
  timestamp_s: number;
  view: number;
  description: string;
}

export interface Perception {
  incident_detected: boolean;
  incident_timestamp_s: number;
  summary: string;
  observations: Observation[];
  location: "inside_penalty_area" | "outside_penalty_area" | "unclear";
  footage_quality: "good" | "fair" | "poor";
  limitations: string;
}

export interface Decision {
  severity: Severity;
  action_type: ActionType;
  restart: Restart;
  confidence: number;
  review_recommended: boolean;
  explanation: string;
  key_factors: string[];
  cited_rules: string[];
}

export interface GraphNode {
  id: string;
  type: NodeType;
  label: string;
  detail: string;
  timestamp_s: number | null;
  view: number | null;
  rule_id: string | null;
  confidence: number;
  unverified: boolean;
  layer: number;
  order: number;
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: Relation;
}

export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
  warnings: string[];
  fallback: boolean;
}

export interface Comparison {
  reference: { severity: Severity; action_type: ActionType };
  severity_match: boolean | null;
  offence_agrees: boolean | null;
  action_match: boolean;
  points: number;
}

export interface Feedback {
  assessment: string;
  strengths: string[];
  gaps: string[];
  misconceptions: string[];
  rule_refs: string[];
  personalized_tip: string;
  score: number;
  addressed_node_ids: string[];
  missed_node_ids: string[];
}

export interface Attempt {
  id: string;
  answer: { severity: Severity; action_type: ActionType; restart: Restart };
  rationale: string;
  verdict: { vs_ai: Comparison; vs_expert: Comparison | null };
  feedback: Feedback;
  created_at: string;
}

export interface Usage {
  call: string;
  model: string;
  prompt_tokens: number | null;
  output_tokens: number | null;
  thinking_tokens: number | null;
  total_tokens: number | null;
  latency_s: number;
}

export interface CaseView {
  sample_id?: string;
  sample_title?: string;
  id: string;
  mode: "review" | "training";
  source: "upload" | "mvfoul";
  status: Status;
  stage: Stage;
  description: string;
  views: number;
  created_at: string;
  error: string | null;
  revealed: boolean;
  referee_action: "accept" | "more_review" | "reject" | null;
  rules_grounded: boolean;
  incident_timestamp_s: number | null;
  has_expert_label: boolean;
  // only when revealed and done:
  perception?: Perception;
  decision?: Decision;
  graph?: Graph;
  rule_snippets?: Record<string, { title: string; text: string | null }>;
  usage?: Usage[];
  expert_label?: { severity: Severity; action_type: ActionType } | null;
  attempt?: Attempt;
}

export interface SampleCase {
  id: string;
  title: string;
  description: string;
  views: number;
  available: boolean;
  unavailable_reason: string | null;
}

export interface SampleCatalog {
  samples: SampleCase[];
  source: string;
  citation: string;
}

export interface Stats {
  attempts: number;
  avg_points: number | null;
  avg_rationale_score: number | null;
  severity_accuracy: number | null;
  action_accuracy: number | null;
  by_action_type: { action_type: string; attempts: number; correct: number }[];
  common_confusions: { you_said: string; reference: string; count: number }[];
  recent: { case_id: string; created_at: string; points: number; rationale_score: number }[];
}

export interface LawSummary {
  id: string;
  title: string;
  sections: { id: string; title: string }[];
}

export interface LawFull {
  id: string;
  title: string;
  intro: string;
  markdown: string;
  sections: { id: string; title: string; text: string }[];
}
