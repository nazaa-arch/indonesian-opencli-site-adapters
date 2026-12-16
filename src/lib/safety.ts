import type { ActionSpec, AdapterSpec, CompiledPlan, ParamType, PolicyDecision } from "./types";

export function normalizeDigits(value: string): string {
  return value.trim().replace(/\D+/g, "");
}

export function maskDigits(value: string, keepPrefix = 4, keepSuffix = 3): string {
  if (value.length <= keepPrefix + keepSuffix) {
    return "*".repeat(value.length);
  }
  return `${value.slice(0, keepPrefix)}${"*".repeat(
    value.length - keepPrefix - keepSuffix
  )}${value.slice(-keepSuffix)}`;
}

export function redactText(text: string): string {
  return text
    .replace(/\b(Bearer|Token)\s+[A-Za-z0-9._~+/=-]{8,}/gi, "$1 [REDACTED_TOKEN]")
    .replace(/\b\d{2}\.\d{3}\.\d{3}\.\d-\d{3}\.\d{3}\b/g, (m) => maskDigits(m, 2, 3))
    .replace(/(?<!\d)(?:\+62|62|0)8\d{7,11}(?!\d)/g, (m) => maskDigits(m, 4, 2))
    .replace(/(?<!\d)\d{16}(?!\d)/g, (m) => maskDigits(m, 4, 3))
    .replace(/(?<!\d)\d{15}(?!\d)/g, (m) => maskDigits(m, 3, 3))
    .replace(/(?<!\d)\d{13}(?!\d)/g, (m) => maskDigits(m, 3, 2));
}

export function validateSafeUrl(
  rawUrl: string,
  allowedDomains: string[]
): { ok: boolean; reason?: string } {
  let parsed: URL;
  try {
    parsed = new URL(rawUrl);
  } catch {
    return { ok: false, reason: "Invalid target URL." };
  }

  const host = parsed.hostname.toLowerCase();
  const isLocalhost = host === "localhost" || host === "127.0.0.1";
  if (parsed.protocol !== "https:" && !(parsed.protocol === "http:" && isLocalhost)) {
    return { ok: false, reason: `Disallowed URL scheme '${parsed.protocol}'; HTTPS is required.` };
  }
  if (parsed.username || parsed.password) {
    return { ok: false, reason: "Credentials embedded in URL are prohibited." };
  }

  const matched = allowedDomains.some((pattern) => {
    const pat = pattern.toLowerCase().trim();
    if (pat.startsWith("*.")) {
      const bare = pat.slice(2);
      const suffix = pat.slice(1);
      return host === bare || host.endsWith(suffix);
    }
    return host === pat;
  });

  if (!matched) {
    return {
      ok: false,
      reason: `Host '${host}' is outside adapter allowlist [${allowedDomains.join(", ")}].`,
    };
  }
  return { ok: true };
}

export function validateParamValue(
  paramType: ParamType,
  value: string
): { ok: boolean; normalized?: string; error?: string } {
  const cleaned = value.trim();
  if (!cleaned) {
    return { ok: false, error: "Parameter value cannot be empty." };
  }

  if (paramType === "npwp") {
    const digits = normalizeDigits(cleaned);
    if (digits.length !== 15 && digits.length !== 16) {
      return { ok: false, error: "NPWP must contain 15 (legacy) or 16 (Coretax/NIK) digits." };
    }
    return { ok: true, normalized: digits };
  }
  if (paramType === "nik") {
    const digits = normalizeDigits(cleaned);
    if (digits.length !== 16 || digits.startsWith("00")) {
      return { ok: false, error: "NIK must contain 16 digits with a valid province prefix." };
    }
    return { ok: true, normalized: digits };
  }
  if (paramType === "nib") {
    const digits = normalizeDigits(cleaned);
    if (digits.length !== 13) {
      return { ok: false, error: "NIB must contain exactly 13 digits." };
    }
    return { ok: true, normalized: digits };
  }
  if (paramType === "kbli") {
    if (!/^\d{5}$/.test(cleaned)) {
      return { ok: false, error: "KBLI must be a 5-digit code (e.g., 62019)." };
    }
    return { ok: true, normalized: cleaned };
  }
  if (paramType === "period") {
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(cleaned)) {
      return { ok: false, error: "Period must use YYYY-MM format." };
    }
    return { ok: true, normalized: cleaned };
  }
  if (paramType === "date") {
    if (!/^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/.test(cleaned)) {
      return { ok: false, error: "Date must use YYYY-MM-DD format." };
    }
    return { ok: true, normalized: cleaned };
  }
  if (paramType === "billing_code") {
    const digits = normalizeDigits(cleaned);
    if (digits.length !== 15) {
      return { ok: false, error: "Kode Billing must contain 15 digits." };
    }
    return { ok: true, normalized: digits };
  }
  if (paramType === "idr_amount") {
    const digits = normalizeDigits(cleaned);
    if (!digits || Number(digits) <= 0) {
      return { ok: false, error: "Amount must be a positive integer in IDR." };
    }
    return { ok: true, normalized: String(Number(digits)) };
  }
  if (paramType === "currency") {
    const upper = cleaned.toUpperCase();
    if (!/^[A-Z]{3}$/.test(upper)) {
      return { ok: false, error: "Currency must be a 3-letter ISO code (e.g., USD)." };
    }
    return { ok: true, normalized: upper };
  }
  if (paramType === "text") {
    if (cleaned.length > 200 || /[\r\n\0]/.test(cleaned)) {
      return { ok: false, error: "Text exceeds 200 chars or contains control characters." };
    }
    return { ok: true, normalized: cleaned };
  }
  if (!/^[A-Za-z0-9._:/-]{1,80}$/.test(cleaned)) {
    return { ok: false, error: "Identifier contains disallowed characters." };
  }
  return { ok: true, normalized: cleaned };
}

export function compileSafePlan(
  adapter: AdapterSpec,
  action: ActionSpec,
  rawParams: Record<string, string>,
  options: { target: "opencli" | "browser-mcp"; confirm: boolean; dryRun: boolean }
): { plan?: CompiledPlan; errors: string[] } {
  const targetUrl = new URL(action.targetPath.replace(/^\//, ""), `${adapter.baseUrl.replace(/\/$/, "")}/`).toString();
  const urlCheck = validateSafeUrl(targetUrl, adapter.allowedDomains);
  if (!urlCheck.ok) {
    return { errors: [urlCheck.reason ?? "Unsafe URL"] };
  }

  const normalized: Record<string, string> = {};
  const errors: string[] = [];

  for (const param of action.params) {
    const raw = rawParams[param.name] ?? param.example ?? "";
    const result = validateParamValue(param.paramType, raw);
    if (!result.ok || !result.normalized) {
      errors.push(`${param.name}: ${result.error}`);
    } else {
      normalized[param.name] = result.normalized;
    }
  }
  if (errors.length > 0) {
    return { errors };
  }

  const hasHumanCheckpoint = action.steps.some((s) => s.humanCheckpoint);
  let policy: PolicyDecision;

  if (action.riskLevel === "blocked_human_only") {
    policy = {
      allowed: false,
      status: "BLOCKED_HUMAN_ONLY",
      reasons: [action.humanCheckpointReason ?? "Blocked: requires human OTP/CAPTCHA/e-Sign."],
      requiresConfirmation: true,
      humanCheckpointRequired: true,
    };
  } else if (action.requiresConfirmation && !options.confirm && !options.dryRun) {
    policy = {
      allowed: false,
      status: "REQUIRES_CONFIRMATION",
      reasons: [`Action '${action.name}' requires explicit confirmation.`],
      requiresConfirmation: true,
      humanCheckpointRequired: hasHumanCheckpoint,
    };
  } else if (action.requiresConfirmation && !options.confirm && options.dryRun) {
    policy = {
      allowed: true,
      status: "DRY_RUN_CONFIRMATION_PENDING",
      reasons: ["Dry-run preview generated; pass --confirm before execution."],
      requiresConfirmation: true,
      humanCheckpointRequired: hasHumanCheckpoint,
    };
  } else {
    policy = {
      allowed: true,
      status: "ALLOWED",
      reasons: hasHumanCheckpoint
        ? [action.humanCheckpointReason ?? "Contains human login/OTP checkpoint."]
        : [],
      requiresConfirmation: action.requiresConfirmation,
      humanCheckpointRequired: hasHumanCheckpoint,
    };
  }

  const redactedParams: Record<string, string> = {};
  for (const [k, v] of Object.entries(normalized)) {
    const spec = action.params.find((p) => p.name === k);
    redactedParams[k] = spec?.sensitive ? maskDigits(v, 4, 2) : redactText(v);
  }

  const commands = policy.allowed
    ? action.steps.map((step) => {
        const rendered = step.valueTemplate
          ? step.valueTemplate.replace(/\{(\w+)\}/g, (_, key) => normalized[key] ?? "")
          : "";
        if (options.target === "browser-mcp") {
          if (step.tool === "browser_navigate") {
            return {
              step: step.order,
              mcp_tool: "browser_navigate",
              args: { url: targetUrl, waitFor: step.waitFor ?? "" },
              description: step.description,
            };
          }
          if (step.tool === "browser_checkpoint") {
            return {
              step: step.order,
              mcp_tool: "PAUSE_FOR_HUMAN",
              args: { reason: step.description },
              description: step.description,
            };
          }
          if (step.tool === "browser_fill") {
            return {
              step: step.order,
              mcp_tool: "browser_type",
              args: { selector: step.selector ?? "", text: rendered },
              description: step.description,
            };
          }
          return {
            step: step.order,
            mcp_tool: "browser_snapshot_extract",
            args: { selector: step.selector ?? "", fields: action.outputFields },
            description: step.description,
          };
        }
        return {
          step: step.order,
          opencli_op: step.tool,
          url: step.tool === "browser_navigate" ? targetUrl : null,
          selector: step.selector ?? null,
          value: rendered || null,
          human_checkpoint: Boolean(step.humanCheckpoint),
          description: step.description,
        };
      })
    : [];

  const flags = Object.entries(redactedParams)
    .map(([k, v]) => `--param ${k}=${v}`)
    .join(" ");
  const cliCommand = `opencli run ${adapter.adapterId} ${action.name}${flags ? ` ${flags}` : ""}${
    options.confirm ? " --confirm" : ""
  }`;

  return {
    errors: [],
    plan: {
      adapterId: adapter.adapterId,
      actionName: action.name,
      target: options.target,
      targetUrl,
      riskLevel: action.riskLevel,
      dryRun: options.dryRun,
      policy,
      redactedParams,
      commands,
      cliCommand,
    },
  };
}
