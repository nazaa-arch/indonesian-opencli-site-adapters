export type RiskLevel =
  | "read_only"
  | "draft_write"
  | "sensitive_mutation"
  | "blocked_human_only";

export type AuthMode =
  | "public_portal"
  | "manual_login_handoff"
  | "session_cookie"
  | "oauth_pkce";

export type AdapterCategory =
  | "tax"
  | "social_security"
  | "licensing"
  | "procurement"
  | "ecommerce"
  | "accounting"
  | "banking";

export type ParamType =
  | "npwp"
  | "nik"
  | "nib"
  | "kbli"
  | "period"
  | "date"
  | "billing_code"
  | "idr_amount"
  | "currency"
  | "text"
  | "identifier";

export type StepTool =
  | "browser_navigate"
  | "browser_checkpoint"
  | "browser_fill"
  | "browser_click"
  | "browser_select"
  | "browser_wait"
  | "browser_extract";

export interface ParamSpec {
  name: string;
  paramType: ParamType;
  description: string;
  required: boolean;
  sensitive?: boolean;
  example?: string;
}

export interface StepSpec {
  order: number;
  tool: StepTool;
  description: string;
  selector?: string;
  valueTemplate?: string;
  waitFor?: string;
  humanCheckpoint?: boolean;
}

export interface ActionSpec {
  name: string;
  summary: string;
  targetPath: string;
  riskLevel: RiskLevel;
  requiresConfirmation: boolean;
  humanCheckpointReason?: string;
  params: ParamSpec[];
  steps: StepSpec[];
  outputFields: string[];
}

export interface AdapterSpec {
  adapterId: string;
  name: string;
  portalName: string;
  category: AdapterCategory;
  version?: string;
  baseUrl: string;
  allowedDomains: string[];
  authMode: AuthMode;
  rateLimitRpm: number;
  description: string;
  actions: ActionSpec[];
  notes?: string[];
}

export interface PolicyDecision {
  allowed: boolean;
  status: string;
  reasons: string[];
  requiresConfirmation: boolean;
  humanCheckpointRequired: boolean;
}

export interface CompiledPlan {
  adapterId: string;
  actionName: string;
  target: "opencli" | "browser-mcp";
  targetUrl: string;
  riskLevel: RiskLevel;
  dryRun: boolean;
  policy: PolicyDecision;
  redactedParams: Record<string, string>;
  commands: Record<string, unknown>[];
  cliCommand: string;
}
