import rawCatalog from "../../indonesian_opencli_adapters/catalog.json";
import type {
  AdapterCategory,
  AdapterSpec,
  AuthMode,
  ParamType,
  RiskLevel,
  StepTool,
} from "./types";

interface RawParam {
  name: string;
  param_type: string;
  description: string;
  required?: boolean;
  sensitive?: boolean;
  example?: string;
}

interface RawStep {
  order: number;
  tool: string;
  description: string;
  selector?: string;
  value_template?: string;
  wait_for?: string;
  human_checkpoint?: boolean;
}

interface RawAction {
  name: string;
  summary: string;
  target_path: string;
  risk_level: string;
  requires_confirmation?: boolean;
  human_checkpoint_reason?: string;
  params?: RawParam[];
  steps?: RawStep[];
  output_fields?: string[];
}

interface RawAdapter {
  adapter_id: string;
  name: string;
  portal_name: string;
  category: string;
  version?: string;
  base_url: string;
  allowed_domains: string[];
  auth_mode: string;
  rate_limit_rpm: number;
  description: string;
  notes?: string[];
  actions: RawAction[];
}

/** Single-source catalog loaded directly from `indonesian_opencli_adapters/catalog.json`. */
export const INDONESIAN_ADAPTERS: AdapterSpec[] = (rawCatalog as RawAdapter[]).map((raw) => ({
  adapterId: raw.adapter_id,
  name: raw.name,
  portalName: raw.portal_name,
  category: raw.category as AdapterCategory,
  version: raw.version,
  baseUrl: raw.base_url,
  allowedDomains: raw.allowed_domains,
  authMode: raw.auth_mode as AuthMode,
  rateLimitRpm: raw.rate_limit_rpm,
  description: raw.description,
  notes: raw.notes ?? [],
  actions: raw.actions.map((act) => ({
    name: act.name,
    summary: act.summary,
    targetPath: act.target_path,
    riskLevel: act.risk_level as RiskLevel,
    requiresConfirmation: Boolean(act.requires_confirmation),
    humanCheckpointReason: act.human_checkpoint_reason,
    params: (act.params ?? []).map((p) => ({
      name: p.name,
      paramType: p.param_type as ParamType,
      description: p.description,
      required: p.required ?? true,
      sensitive: Boolean(p.sensitive),
      example: p.example,
    })),
    steps: (act.steps ?? []).map((s) => ({
      order: s.order,
      tool: s.tool as StepTool,
      description: s.description,
      selector: s.selector,
      valueTemplate: s.value_template,
      waitFor: s.wait_for,
      humanCheckpoint: Boolean(s.human_checkpoint),
    })),
    outputFields: act.output_fields ?? [],
  })),
}));
