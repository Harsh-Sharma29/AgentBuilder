import { ApiStatus } from "@/components/api-status";

export default function HomePage() {
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

  return (
    <main className="card">
      <h1 className="title">uap Platform Foundation</h1>
      <p className="subtitle">Live health status of the backend API service.</p>
      <ApiStatus apiBaseUrl={apiBaseUrl} />
    </main>
  );
}
