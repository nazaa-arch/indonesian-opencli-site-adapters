"use client";

import { useId, useMemo, useState } from "react";
import { INDONESIAN_ADAPTERS } from "../lib/adapters";
import { compileSafePlan } from "../lib/safety";
import type { AdapterCategory, RiskLevel } from "../lib/types";

const CATEGORIES: Array<{ value: "all" | AdapterCategory; label: string }> = [
  { value: "all", label: "All Categories" },
  { value: "tax", label: "Tax (DJP)" },
  { value: "social_security", label: "Social Security (BPJS)" },
  { value: "licensing", label: "Licensing (OSS RBA)" },
  { value: "procurement", label: "Procurement (LPSE)" },
  { value: "banking", label: "Banking (BI Kurs)" },
  { value: "ecommerce", label: "E-Commerce" },
  { value: "accounting", label: "Accounting / Local ERP" },
];

export default function AdapterCatalogPage() {
  const categoryId = useId();
  const targetId = useId();
  const modeId = useId();
  const [categoryFilter, setCategoryFilter] = useState<"all" | AdapterCategory>("all");
  const [selectedAdapterId, setSelectedAdapterId] = useState<string>(
    INDONESIAN_ADAPTERS[0].adapterId
  );
  const [selectedActionName, setSelectedActionName] = useState<string>(
    INDONESIAN_ADAPTERS[0].actions[0].name
  );
  const [target, setTarget] = useState<"opencli" | "browser-mcp">("browser-mcp");
  const [dryRun, setDryRun] = useState<boolean>(true);
  const [confirm, setConfirm] = useState<boolean>(false);
  const [paramValues, setParamValues] = useState<Record<string, string>>({});

  const filteredAdapters = useMemo(() => {
    if (categoryFilter === "all") return INDONESIAN_ADAPTERS;
    return INDONESIAN_ADAPTERS.filter((a) => a.category === categoryFilter);
  }, [categoryFilter]);

  const activeAdapter = useMemo(
    () =>
      filteredAdapters.find((a) => a.adapterId === selectedAdapterId) ??
      filteredAdapters[0] ??
      INDONESIAN_ADAPTERS[0],
    [filteredAdapters, selectedAdapterId]
  );

  const activeAction = useMemo(
    () =>
      activeAdapter.actions.find((act) => act.name === selectedActionName) ??
      activeAdapter.actions[0],
    [activeAdapter, selectedActionName]
  );

  const compiled = useMemo(
    () =>
      compileSafePlan(activeAdapter, activeAction, paramValues, {
        target,
        confirm,
        dryRun,
      }),
    [activeAdapter, activeAction, paramValues, target, confirm, dryRun]
  );

  function handleCategoryChange(nextCategory: "all" | AdapterCategory) {
    setCategoryFilter(nextCategory);
    const nextList =
      nextCategory === "all"
        ? INDONESIAN_ADAPTERS
        : INDONESIAN_ADAPTERS.filter((a) => a.category === nextCategory);
    if (nextList.length > 0 && !nextList.some((a) => a.adapterId === selectedAdapterId)) {
      setSelectedAdapterId(nextList[0].adapterId);
      setSelectedActionName(nextList[0].actions[0].name);
      setParamValues({});
      setConfirm(false);
    }
  }

  function handleSelectAdapter(adapterId: string) {
    setSelectedAdapterId(adapterId);
    const next = INDONESIAN_ADAPTERS.find((a) => a.adapterId === adapterId);
    if (next && next.actions.length > 0) {
      setSelectedActionName(next.actions[0].name);
      setParamValues({});
      setConfirm(false);
    }
  }

  function renderRiskBadge(risk: RiskLevel) {
    return <span className={`badge badge--${risk}`}>{risk}</span>;
  }

  return (
    <div className="page-shell">
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      <header className="site-header">
        <div>
          <h1 id="main-content" tabIndex={-1} style={{ margin: 0, fontSize: "1.6rem" }}>
            Indonesian OpenCLI &amp; Browser-MCP Site Adapters
          </h1>
          <p style={{ margin: "0.35rem 0 0", color: "var(--text-muted)" }}>
            Policy-gated, zero-PII-leakage automation adapters synced from{" "}
            <code>catalog.json</code>.
          </p>
        </div>
        <nav aria-label="Primary">
          <span className="badge badge--read_only">
            {INDONESIAN_ADAPTERS.length} Adapters · v2.0.0
          </span>
        </nav>
      </header>

      <main className="dashboard-grid">
        <section className="panel" aria-labelledby="catalog-heading">
          <h2 id="catalog-heading" style={{ marginTop: 0 }}>
            Portal Adapter Catalog
          </h2>

          <div className="controls-row">
            <div className="field">
              <label htmlFor={categoryId}>Filter by domain category</label>
              <select
                id={categoryId}
                className="select"
                value={categoryFilter}
                onChange={(e) => handleCategoryChange(e.target.value as "all" | AdapterCategory)}
              >
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-labelledby="adapter-table-caption"
            className="table-wrapper"
          >
            <table>
              <caption id="adapter-table-caption">
                Registered Indonesian business portal adapters ({filteredAdapters.length})
              </caption>
              <thead>
                <tr>
                  <th scope="col">Adapter</th>
                  <th scope="col">Allowed Domains</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredAdapters.map((adapter) => (
                  <tr key={adapter.adapterId}>
                    <th scope="row">
                      <button
                        type="button"
                        className={
                          adapter.adapterId === activeAdapter.adapterId
                            ? "btn"
                            : "btn btn--secondary"
                        }
                        onClick={() => handleSelectAdapter(adapter.adapterId)}
                      >
                        {adapter.name}
                      </button>
                      <div className="field-hint" style={{ marginTop: "0.35rem" }}>
                        {adapter.adapterId} · {adapter.rateLimitRpm} rpm
                      </div>
                    </th>
                    <td>{adapter.allowedDomains.join(", ")}</td>
                    <td>
                      {adapter.actions.map((act) => (
                        <div key={act.name} style={{ marginBottom: "0.35rem" }}>
                          {renderRiskBadge(act.riskLevel)} <code>{act.name}</code>
                        </div>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel" aria-labelledby="planner-heading">
          <h2 id="planner-heading" style={{ marginTop: 0 }}>
            Safe Plan &amp; Policy Preview
          </h2>

          <div className="controls-row">
            <div className="field">
              <label htmlFor="action-select">Action ({activeAdapter.adapterId})</label>
              <select
                id="action-select"
                className="select"
                value={activeAction.name}
                onChange={(e) => {
                  setSelectedActionName(e.target.value);
                  setParamValues({});
                  setConfirm(false);
                }}
              >
                {activeAdapter.actions.map((act) => (
                  <option key={act.name} value={act.name}>
                    {act.name} ({act.riskLevel})
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label htmlFor={targetId}>Target runtime</label>
              <select
                id={targetId}
                className="select"
                value={target}
                onChange={(e) => setTarget(e.target.value as "opencli" | "browser-mcp")}
              >
                <option value="browser-mcp">Browser-MCP Tool Plan</option>
                <option value="opencli">OpenCLI Manifest Plan</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor={modeId}>Evaluation mode</label>
              <select
                id={modeId}
                className="select"
                value={dryRun ? "dry-run" : "execute"}
                onChange={(e) => setDryRun(e.target.value === "dry-run")}
              >
                <option value="dry-run">Dry-Run Preview</option>
                <option value="execute">Execute (--execute)</option>
              </select>
            </div>
          </div>

          <p style={{ marginTop: 0, color: "var(--text-muted)" }}>{activeAction.summary}</p>
          <p className="field-hint" style={{ marginTop: "-0.35rem", marginBottom: "0.75rem" }}>
            Sensitive parameters are rendered as <code>{"${SENSITIVE:<name>}"}</code> bindings in
            generated commands — never raw PII.
          </p>

          <form onSubmit={(e) => e.preventDefault()}>
            {activeAction.params.map((param) => {
              const inputId = `param-${param.name}`;
              const hintId = `hint-${param.name}`;
              return (
                <div className="field" key={param.name} style={{ marginBottom: "0.75rem" }}>
                  <label htmlFor={inputId}>
                    {param.name} ({param.paramType})
                    {param.sensitive ? " · PII Binding" : ""}
                  </label>
                  <span id={hintId} className="field-hint">
                    {param.description}
                  </span>
                  <input
                    id={inputId}
                    className="input"
                    aria-describedby={hintId}
                    value={paramValues[param.name] ?? param.example ?? ""}
                    onChange={(e) =>
                      setParamValues((prev) => ({ ...prev, [param.name]: e.target.value }))
                    }
                    required={param.required}
                  />
                </div>
              );
            })}

            {activeAction.requiresConfirmation && (
              <div style={{ marginBlock: "0.75rem" }}>
                <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                  <input
                    type="checkbox"
                    checked={confirm}
                    onChange={(e) => setConfirm(e.target.checked)}
                  />
                  Confirm state-changing action (--confirm)
                </label>
              </div>
            )}
          </form>

          <div aria-live="polite" style={{ marginTop: "1rem" }}>
            {compiled.errors.length > 0 ? (
              <div className="badge badge--blocked_human_only">
                Validation Error: {compiled.errors.join("; ")}
              </div>
            ) : compiled.plan ? (
              <>
                <div>
                  Policy Status: <strong>{compiled.plan.policy.status}</strong>{" "}
                  {renderRiskBadge(compiled.plan.riskLevel)}
                </div>
                <pre className="code-block">
                  <code>{JSON.stringify(compiled.plan, null, 2)}</code>
                </pre>
              </>
            ) : null}
          </div>
        </section>
      </main>
    </div>
  );
}
