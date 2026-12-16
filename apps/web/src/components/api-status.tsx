"use client";

import { useEffect, useState } from "react";

interface HealthPayload {
  status: string;
  service: string;
  version: string;
}

type ProbeState =
  | { kind: "loading" }
  | {
      kind: "ok";
      httpStatus: number;
      requestId: string | null;
      payload: HealthPayload;
    }
  | {
      kind: "error";
      message: string;
      httpStatus: number | null;
    };

function isHealthPayload(value: unknown): value is HealthPayload {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const record = value as Record<string, unknown>;
  return (
    typeof record.status === "string" &&
    typeof record.service === "string" &&
    typeof record.version === "string"
  );
}

async function fetchHealthState(
  apiBaseUrl: string,
  signal: AbortSignal,
): Promise<ProbeState> {
  try {
    const response = await fetch(`${apiBaseUrl}/healthz`, {
      method: "GET",
      cache: "no-store",
      signal,
    });

    if (!response.ok) {
      return {
        kind: "error",
        httpStatus: response.status,
        message: `API returned HTTP ${response.status}`,
      };
    }

    const data: unknown = await response.json();
    if (!isHealthPayload(data)) {
      return {
        kind: "error",
        httpStatus: response.status,
        message: "Unexpected /healthz response shape",
      };
    }

    return {
      kind: "ok",
      httpStatus: response.status,
      requestId: response.headers.get("x-request-id"),
      payload: data,
    };
  } catch (err: unknown) {
    const message =
      err instanceof Error ? err.message : "Unable to reach API /healthz endpoint";
    return {
      kind: "error",
      httpStatus: null,
      message,
    };
  }
}

interface ApiStatusProps {
  apiBaseUrl: string;
}

export function ApiStatus({ apiBaseUrl }: ApiStatusProps) {
  const [state, setState] = useState<ProbeState>({ kind: "loading" });
  const [refreshCount, setRefreshCount] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 3000);

    void fetchHealthState(apiBaseUrl, controller.signal)
      .then((nextState) => {
        if (active) {
          setState(nextState);
        }
      })
      .finally(() => {
        window.clearTimeout(timer);
      });

    return () => {
      active = false;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [apiBaseUrl, refreshCount]);

  function handleRefresh(): void {
    setState({ kind: "loading" });
    setRefreshCount((prev) => prev + 1);
  }

  const badgeClass =
    state.kind === "ok"
      ? "badge badge-ok"
      : state.kind === "error"
        ? "badge badge-error"
        : "badge badge-loading";

  const badgeLabel =
    state.kind === "ok"
      ? "Healthy"
      : state.kind === "error"
        ? "Unavailable"
        : "Checking...";

  return (
    <section aria-live="polite">
      <div className="header">
        <strong>API `/healthz`</strong>
        <span className={badgeClass}>{badgeLabel}</span>
      </div>

      <dl className="details">
        <dt>Endpoint</dt>
        <dd>{apiBaseUrl}/healthz</dd>

        {state.kind === "ok" ? (
          <>
            <dt>HTTP Status</dt>
            <dd>{state.httpStatus}</dd>
            <dt>Service</dt>
            <dd>
              {state.payload.service} ({state.payload.version})
            </dd>
            <dt>Status</dt>
            <dd>{state.payload.status}</dd>
            {state.requestId ? (
              <>
                <dt>Request ID</dt>
                <dd>{state.requestId}</dd>
              </>
            ) : null}
          </>
        ) : null}

        {state.kind === "error" ? (
          <>
            {state.httpStatus !== null ? (
              <>
                <dt>HTTP Status</dt>
                <dd>{state.httpStatus}</dd>
              </>
            ) : null}
            <dt>Detail</dt>
            <dd>{state.message}</dd>
          </>
        ) : null}
      </dl>

      <div className="actions">
        <button
          type="button"
          className="button"
          onClick={handleRefresh}
          disabled={state.kind === "loading"}
        >
          {state.kind === "loading" ? "Checking..." : "Refresh status"}
        </button>
      </div>
    </section>
  );
}
