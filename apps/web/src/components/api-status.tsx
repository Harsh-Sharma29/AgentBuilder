"use client";

import { useCallback, useEffect, useState } from "react";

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

interface ApiStatusProps {
  apiBaseUrl: string;
}

export function ApiStatus({ apiBaseUrl }: ApiStatusProps) {
  const [state, setState] = useState<ProbeState>({ kind: "loading" });

  const checkHealth = useCallback(async () => {
    setState({ kind: "loading" });
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 3000);

    try {
      const response = await fetch(`${apiBaseUrl}/healthz`, {
        method: "GET",
        cache: "no-store",
        signal: controller.signal,
      });

      if (!response.ok) {
        setState({
          kind: "error",
          httpStatus: response.status,
          message: `API returned HTTP ${response.status}`,
        });
        return;
      }

      const data: unknown = await response.json();
      if (!isHealthPayload(data)) {
        setState({
          kind: "error",
          httpStatus: response.status,
          message: "Unexpected /healthz response shape",
        });
        return;
      }

      setState({
        kind: "ok",
        httpStatus: response.status,
        requestId: response.headers.get("x-request-id"),
        payload: data,
      });
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Unable to reach API /healthz endpoint";
      setState({
        kind: "error",
        httpStatus: null,
        message,
      });
    } finally {
      window.clearTimeout(timer);
    }
  }, [apiBaseUrl]);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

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
          onClick={() => void checkHealth()}
          disabled={state.kind === "loading"}
        >
          {state.kind === "loading" ? "Checking..." : "Refresh status"}
        </button>
      </div>
    </section>
  );
}
